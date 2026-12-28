use super::identity::groups::{Groups, fold, group_summary};
use crate::{
    Actor, ArtistCatalog, Error, Recording, Result,
    catalog::{
        ServiceTrack, audiobook_chapters_on, is_podcast_on, readable_recordings_on,
        recently_heard_on, recordings_on, sample_genres_on, sample_same_artist_on, seed_genres_on,
    },
};
use rand::seq::SliceRandom;
use serde::{Deserialize, Serialize};
use std::{
    collections::{HashMap, HashSet},
    time::{Duration, Instant},
};
use utoipa::ToSchema;
use uuid::Uuid;

const TRACKS: usize = 25;
const ENOUGH_FROM_LIBRARY: usize = 10;
const POOL: i64 = 60;
const SAME_ARTIST_POOL: i64 = 25;
const SAME_ARTIST_SHARE: usize = TRACKS / 5;
const TRACKS_PER_ARTIST: usize = 3;
const NEAREST_ARTISTS: usize = 10;
const SIMILAR_ARTIST_SEARCHES: usize = 2;
const DISTINCTIVE_TITLE: usize = 6;
const MAX_HEARD: usize = 500;
const SIMILAR_ARTISTS_BUDGET: Duration = Duration::from_secs(6);
const SERVICES_BUDGET: Duration = Duration::from_secs(10);

#[derive(Default, Deserialize, ToSchema)]
#[serde(deny_unknown_fields)]
pub struct StartRecordingRadio {
    #[serde(default)]
    #[schema(max_items = 500)]
    pub heard: Vec<String>,
}

#[derive(Serialize, ToSchema)]
pub struct RecordingRadio {
    pub tracks: Vec<Recording>,
    pub service_tracks: Vec<ServiceRadioTrack>,
}

#[derive(Serialize, ToSchema)]
pub struct ServiceRadioTrack {
    pub installation_id: String,
    pub installation_revision: i64,
    pub provider_recording_id: String,
}

impl ArtistCatalog {
    #[tracing::instrument(level = "debug", skip_all, fields(operation = "recording_radio", request_id = %Uuid::new_v4()))]
    pub async fn recording_radio(
        &self,
        actor: &Actor,
        recording: &str,
        request: StartRecordingRadio,
    ) -> Result<RecordingRadio> {
        let started = Instant::now();
        let result = self.build_recording_radio(actor, recording, request).await;
        tracing::debug!(
            outcome = result
                .as_ref()
                .map_or_else(|error| error.code(), |_| "success"),
            tracks = result.as_ref().map_or(0, |radio| radio.tracks.len()),
            service_tracks = result
                .as_ref()
                .map_or(0, |radio| radio.service_tracks.len()),
            elapsed_ms = started.elapsed().as_millis() as u64,
            "Recording radio built"
        );
        result
    }

    async fn build_recording_radio(
        &self,
        actor: &Actor,
        recording: &str,
        request: StartRecordingRadio,
    ) -> Result<RecordingRadio> {
        if request.heard.len() > MAX_HEARD {
            return Err(Error::Invalid(
                "Send at most 500 recordings that already played".into(),
            ));
        }
        let id = Uuid::parse_str(recording).map_err(|_| Error::NotFound)?;
        let mut heard = request.heard;
        heard.push(recording.to_owned());
        let heard = serde_json::to_string(&heard)
            .map_err(|_| Error::Internal("Played recordings could not be encoded".into()))?;

        let (seed, genres, group, chapters) = {
            let mut tx = self.store.pool.begin().await?;
            actor.check_session_on(&mut tx).await?;
            let seed = recordings_on(&mut tx, &self.host, actor, &[id])
                .await?
                .pop()
                .ok_or(Error::NotFound)?;
            let chapters = audiobook_chapters_on(&mut tx, actor).await?;
            if chapters.contains(recording) || is_podcast_on(&mut tx, recording).await? {
                return Ok(RecordingRadio {
                    tracks: Vec::new(),
                    service_tracks: Vec::new(),
                });
            }
            let genres = seed_genres_on(&mut tx, actor, recording).await?;
            let group: Option<String> = sqlx::query_scalar(
                "SELECT group_id FROM recording_artist_identity_choices
                 WHERE user_id = ? AND recording_id = ? AND retired = 0 AND association_id IS NOT NULL",
            )
            .bind(actor.id())
            .bind(recording)
            .fetch_optional(&mut *tx)
            .await?;
            let group = match group {
                Some(group) => group_summary(&mut tx, actor, &group).await?,
                None => None,
            };
            (seed, genres, group, chapters)
        };
        let similar = match &group {
            Some(group) => {
                tokio::time::timeout(SIMILAR_ARTISTS_BUDGET, self.similar_artists(actor, group))
                    .await
                    .unwrap_or_else(|_| Ok(Vec::new()))?
            }
            None => Vec::new(),
        };
        let groups: Vec<String> = similar
            .iter()
            .filter_map(|artist| artist.chosen_artist_id.clone())
            .collect();

        let tracks = {
            let mut tx = self.store.pool.begin().await?;
            actor.check_session_on(&mut tx).await?;
            let mut alike =
                sample_genres_on(&mut tx, &self.host, actor, &genres, &heard, POOL).await?;
            if !groups.is_empty() {
                alike.extend(
                    self.sample(
                        actor,
                        Groups::Many(&groups),
                        Some(TRACKS_PER_ARTIST as i64),
                        &mut tx,
                    )
                    .await?
                    .into_iter()
                    .map(|pick| pick.recording),
                );
            }
            let own = sample_same_artist_on(
                &mut tx,
                &self.host,
                actor,
                recording,
                &heard,
                SAME_ARTIST_POOL,
            )
            .await?;
            let recent: HashSet<String> = recently_heard_on(&mut tx, actor)
                .await?
                .into_iter()
                .collect();
            let alike = self.read_pool(&mut tx, actor, alike).await?;
            let own = self.read_pool(&mut tx, actor, own).await?;
            let mut played: HashSet<String> = serde_json::from_str(&heard)
                .map_err(|_| Error::Internal("Played recordings could not be read".into()))?;
            played.extend(chapters);
            tx.commit().await?;
            choose(&seed, alike, own, &recent, &played)
        };

        let service_tracks = if tracks.len() < ENOUGH_FROM_LIBRARY
            && self.automatic_service_search_allowed(actor).await?
        {
            let mut names: Vec<String> = similar
                .into_iter()
                .take(NEAREST_ARTISTS)
                .map(|artist| artist.name)
                .collect();
            names.shuffle(&mut rand::thread_rng());
            names.truncate(SIMILAR_ARTIST_SEARCHES);
            if names.is_empty() {
                names.extend(genres.first().map(|genre| genre.label.clone()));
            }
            names.push(seed.artist.clone());
            names.retain(|name| !name.trim().is_empty());
            let found = self
                .catalog
                .songs_from_services(
                    actor,
                    &names,
                    &heard,
                    tokio::time::Instant::now() + SERVICES_BUDGET,
                )
                .await?;
            choose_from_services(&seed, &tracks, found, TRACKS - tracks.len())
        } else {
            Vec::new()
        };
        actor.check_session(&self.store).await?;
        Ok(RecordingRadio {
            tracks,
            service_tracks,
        })
    }

    async fn read_pool(
        &self,
        tx: &mut sqlx::Transaction<'_, sqlx::Sqlite>,
        actor: &Actor,
        ids: Vec<String>,
    ) -> Result<Vec<Recording>> {
        let ids = ids
            .iter()
            .map(|id| {
                Uuid::parse_str(id)
                    .map_err(|_| Error::Internal("Stored recording identity is invalid".into()))
            })
            .collect::<Result<Vec<_>>>()?;
        readable_recordings_on(&mut *tx, &self.host, actor, &ids).await
    }
}

fn song(title: &str, artist: &str) -> (String, String) {
    (fold(title), fold(artist))
}

fn same_song(found: &str, seed: &str) -> bool {
    found == seed || (seed.chars().count() >= DISTINCTIVE_TITLE && found.contains(seed))
}

fn choose(
    seed: &Recording,
    mut alike: Vec<Recording>,
    mut own: Vec<Recording>,
    recent: &HashSet<String>,
    played: &HashSet<String>,
) -> Vec<Recording> {
    let mut random = rand::thread_rng();
    for pool in [&mut alike, &mut own] {
        pool.shuffle(&mut random);
        pool.sort_by_key(|track| recent.contains(&track.id));
    }
    let seed_artist = fold(&seed.artist);
    let mut seen = HashSet::from([song(&seed.title, &seed.artist)]);
    let mut per_artist: HashMap<String, usize> = HashMap::new();
    let mut chosen = Vec::new();
    let mut spare = Vec::new();
    for track in alike {
        let artist = fold(&track.artist);
        if artist == seed_artist {
            own.push(track);
            continue;
        }
        if played.contains(&track.id) || !seen.insert(song(&track.title, &track.artist)) {
            continue;
        }
        let count = per_artist.entry(artist).or_default();
        *count += 1;
        if *count > TRACKS_PER_ARTIST {
            spare.push(track);
        } else {
            chosen.push(track);
        }
    }
    own.retain(|track| {
        !played.contains(&track.id) && seen.insert(song(&track.title, &track.artist))
    });
    let mut rest = own.split_off(own.len().min(SAME_ARTIST_SHARE));
    chosen.truncate(TRACKS - own.len());
    chosen.append(&mut own);
    chosen.append(&mut spare);
    chosen.append(&mut rest);
    chosen.truncate(TRACKS);
    chosen.shuffle(&mut random);
    spread(chosen, seed_artist, |track| fold(&track.artist))
}

fn choose_from_services(
    seed: &Recording,
    tracks: &[Recording],
    mut found: Vec<ServiceTrack>,
    room: usize,
) -> Vec<ServiceRadioTrack> {
    found.shuffle(&mut rand::thread_rng());
    let title = fold(&seed.title);
    let mut seen: HashSet<_> = tracks
        .iter()
        .map(|track| song(&track.title, &track.artist))
        .collect();
    found.retain(|track| {
        !same_song(&fold(&track.details.title), &title)
            && seen.insert(song(&track.details.title, &track.details.artist))
    });
    found.truncate(room);
    let previous = tracks.last().map_or(&seed.artist, |track| &track.artist);
    spread(found, fold(previous), |track| fold(&track.details.artist))
        .into_iter()
        .map(|track| ServiceRadioTrack {
            installation_id: track.installation_id,
            installation_revision: track.installation_revision,
            provider_recording_id: track.details.id,
        })
        .collect()
}

fn spread<T>(mut tracks: Vec<T>, mut previous: String, artist: impl Fn(&T) -> String) -> Vec<T> {
    let mut ordered = Vec::with_capacity(tracks.len());
    while !tracks.is_empty() {
        let next = tracks
            .iter()
            .position(|track| artist(track) != previous)
            .unwrap_or(0);
        let track = tracks.remove(next);
        previous = artist(&track);
        ordered.push(track);
    }
    ordered
}

#[cfg(test)]
mod tests {
    use super::*;

    fn track(id: &str, artist: &str) -> Recording {
        Recording {
            id: id.into(),
            library_id: "library".into(),
            release_id: None,
            title: id.into(),
            inherited_title: id.into(),
            inherited_artist: artist.into(),
            artist: artist.into(),
            artist_id: None,
            album: None,
            duration_ms: 200_000,
            available: true,
            plays_from_services: false,
            liked: false,
            credited_artists: None,
        }
    }

    fn pool(prefix: &str, artists: usize, each: usize) -> Vec<Recording> {
        (0..artists)
            .flat_map(|artist| {
                (0..each).map(move |song| {
                    track(
                        &format!("{prefix}-{artist}-{song}"),
                        &format!("{prefix} {artist}"),
                    )
                })
            })
            .collect()
    }

    fn own(count: usize) -> Vec<Recording> {
        (0..count)
            .map(|song| track(&format!("own-{song}"), "Seed"))
            .collect()
    }

    #[test]
    fn one_artist_never_takes_over_a_varied_genre() {
        let chosen = choose(
            &track("seed", "Seed"),
            pool("genre", 12, 10),
            own(20),
            &HashSet::new(),
            &HashSet::new(),
        );
        assert_eq!(chosen.len(), TRACKS);
        let mut counts = HashMap::new();
        for track in &chosen {
            *counts.entry(track.artist.clone()).or_insert(0) += 1;
        }
        assert_eq!(counts["Seed"], SAME_ARTIST_SHARE);
        assert!(
            counts
                .iter()
                .all(|(artist, count)| artist == "Seed" || *count <= TRACKS_PER_ARTIST)
        );
    }

    #[test]
    fn the_same_artist_fills_in_when_nothing_else_is_alike() {
        let chosen = choose(
            &track("seed", "Seed"),
            Vec::new(),
            own(12),
            &HashSet::new(),
            &HashSet::new(),
        );
        assert_eq!(chosen.len(), 12);
    }

    #[test]
    fn the_seed_played_songs_and_copies_stay_out() {
        let mut alike = pool("genre", 3, 1);
        alike.push(track("genre-0-0", "GENRE 0"));
        let chosen = choose(
            &track("seed", "Seed"),
            alike,
            vec![track("seed", "SEED"), track("next", "Seed")],
            &HashSet::new(),
            &HashSet::from(["genre-1-0".to_owned()]),
        );
        let mut ids: Vec<_> = chosen.iter().map(|track| track.id.as_str()).collect();
        ids.sort_unstable();
        assert_eq!(ids, ["genre-0-0", "genre-2-0", "next"]);
    }

    #[test]
    fn songs_heard_today_only_play_when_nothing_fresher_is_left() {
        let alike = pool("genre", 30, 1);
        let recent: HashSet<String> = alike.iter().take(5).map(|track| track.id.clone()).collect();
        let chosen = choose(
            &track("seed", "Seed"),
            alike,
            Vec::new(),
            &recent,
            &HashSet::new(),
        );
        assert_eq!(chosen.len(), TRACKS);
        assert!(chosen.iter().all(|track| !recent.contains(&track.id)));
    }

    #[test]
    fn other_versions_of_the_seed_are_the_same_song() {
        assert!(same_song("lemonade (live)", "lemonade"));
        assert!(same_song("love", "love"));
        assert!(!same_song("lovely day", "love"));
    }

    #[test]
    fn an_artist_does_not_follow_themself_while_another_is_left() {
        let ordered = spread(vec!["a", "a", "b", "c"], "a".into(), |name| {
            (*name).to_owned()
        });
        assert_eq!(ordered, ["b", "a", "c", "a"]);
    }
}
