use super::{
    genres::{GenreWindow, Key, genre_recordings},
    push_available,
};
use crate::{Actor, HostDeviceId, Result};
use sqlx::{QueryBuilder, SqliteConnection};
use std::collections::HashSet;

const SEED_GENRES: usize = 4;
const GENRE_POOL: i64 = 2_000;
const RECENTLY_HEARD_SECONDS: i64 = 86_400;

pub(crate) struct SeedGenre {
    pub(crate) key: String,
    pub(crate) label: String,
}

pub(crate) async fn is_podcast_on(
    connection: &mut SqliteConnection,
    recording: &str,
) -> Result<bool> {
    Ok(
        sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM podcast_episodes WHERE recording_id = ?)")
            .bind(recording)
            .fetch_one(connection)
            .await?,
    )
}

pub(crate) async fn audiobook_chapters_on(
    connection: &mut SqliteConnection,
    actor: &Actor,
) -> Result<HashSet<String>> {
    let chapters: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT entry.recording_id FROM audiobooks book
            JOIN playlist_entries entry ON entry.playlist_id = book.playlist_id
                AND entry.deleted = 0 AND entry.recording_id IS NOT NULL
            WHERE book.user_id = ?",
    )
    .bind(actor.id())
    .fetch_all(connection)
    .await?;
    Ok(chapters.into_iter().collect())
}

pub(crate) async fn seed_genres_on(
    connection: &mut SqliteConnection,
    actor: &Actor,
    recording: &str,
) -> Result<Vec<SeedGenre>> {
    let rows: Vec<(i64, String, String)> = sqlx::query_as(
        "SELECT min(origin), genre_key, min(label) FROM (
            SELECT 0 AS origin, g.genre_key, g.label FROM source_genres g
                JOIN sources s ON s.id = g.source_id WHERE s.recording_id = ?
            UNION ALL
            SELECT 1, g.genre_key, g.label FROM musicbrainz_genres g
                JOIN recording_musicbrainz_observations o ON o.entity = g.entity AND o.mbid = g.mbid
                JOIN recordings r ON r.id = o.recording_id AND r.metadata_observation_id = o.observation_id
                WHERE r.id = ? AND g.entity IN ('release_group','recording')
            UNION ALL
            SELECT 1, g.genre_key, g.label FROM musicbrainz_genres g
                JOIN account_artist_identity_groups gr ON gr.provider_key = 'builtin:musicbrainz'
                    AND gr.provider_artist_id = g.mbid
                JOIN recording_artist_identity_choices c ON c.user_id = gr.user_id AND c.group_id = gr.id
                    AND c.retired = 0 AND c.association_id IS NOT NULL
                WHERE g.entity = 'artist' AND c.recording_id = ? AND c.user_id = ?
        ) GROUP BY genre_key ORDER BY 1, 2",
    )
    .bind(recording)
    .bind(recording)
    .bind(recording)
    .bind(actor.id())
    .fetch_all(connection)
    .await?;
    let nearest = rows.first().map(|(origin, _, _)| *origin);
    Ok(rows
        .into_iter()
        .filter(|(origin, _, _)| Some(*origin) == nearest)
        .take(SEED_GENRES)
        .map(|(_, key, label)| SeedGenre { key, label })
        .collect())
}

pub(crate) async fn sample_genres_on(
    connection: &mut SqliteConnection,
    host: &HostDeviceId,
    actor: &Actor,
    genres: &[SeedGenre],
    heard: &str,
    limit: i64,
) -> Result<Vec<String>> {
    if genres.is_empty() {
        return Ok(Vec::new());
    }
    let mut query = QueryBuilder::new("SELECT id FROM (SELECT DISTINCT id FROM (");
    for (index, genre) in genres.iter().enumerate() {
        if index > 0 {
            query.push(" UNION ALL ");
        }
        genre_recordings(
            &mut query,
            host,
            actor,
            &Key::Bound(&genre.key),
            "r.id AS id",
            GenreWindow::Preview { limit: GENRE_POOL },
        );
    }
    query
        .push(")) WHERE id NOT IN (SELECT value FROM json_each(")
        .push_bind(heard.to_owned())
        .push(")) ORDER BY random() LIMIT ")
        .push_bind(limit);
    Ok(query.build_query_scalar().fetch_all(connection).await?)
}

pub(crate) async fn sample_same_artist_on(
    connection: &mut SqliteConnection,
    host: &HostDeviceId,
    actor: &Actor,
    recording: &str,
    heard: &str,
    limit: i64,
) -> Result<Vec<String>> {
    let mut query = QueryBuilder::new(
        "SELECT r.id FROM account_recording_credits seed
            JOIN account_recording_credits credit ON credit.user_id = seed.user_id
                AND credit.artist_id = seed.artist_id
            JOIN recordings r ON r.id = credit.recording_id
            JOIN library_members m ON m.library_id = r.library_id AND m.user_id = seed.user_id
            WHERE seed.recording_id = ",
    );
    query
        .push_bind(recording.to_owned())
        .push(" AND seed.user_id = ")
        .push_bind(actor.id().to_owned())
        .push(
            " AND NOT EXISTS (SELECT 1 FROM podcast_episodes e WHERE e.recording_id = r.id) AND ",
        );
    push_available(&mut query, host, actor.id());
    query
        .push(" AND r.id NOT IN (SELECT value FROM json_each(")
        .push_bind(heard.to_owned())
        .push(")) ORDER BY random() LIMIT ")
        .push_bind(limit);
    Ok(query.build_query_scalar().fetch_all(connection).await?)
}

pub(crate) async fn recently_heard_on(
    connection: &mut SqliteConnection,
    actor: &Actor,
) -> Result<Vec<String>> {
    Ok(sqlx::query_scalar(
        "SELECT recording_id FROM listening_history WHERE user_id = ? AND played_at > unixepoch() - ?",
    )
    .bind(actor.id())
    .bind(RECENTLY_HEARD_SECONDS)
    .fetch_all(connection)
    .await?)
}
