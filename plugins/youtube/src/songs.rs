use crate::{Error, media::Client, recordings::{Credit, SearchEntry}};
use axum::{body::Bytes, http::StatusCode};
use futures_util::StreamExt;
use serde_json::{Value, json};
use std::time::{Duration, Instant};
use url::Url;

const ENDPOINT: &str = "https://music.youtube.com/youtubei/v1/search?prettyPrint=false";
const CLIENT_VERSION: &str = "1.20260707.12.00";
const ONLY_SONGS: &str = "EgWKAQIIAWoKEAoQAxAEEAkQBQ==";
const FIRST_PAGE: &str = "/contents/tabbedSearchResultsRenderer/tabs/0/tabRenderer/content/sectionListRenderer/contents";
const NEXT_PAGE: &str = "/continuationContents/musicShelfContinuation";
const PAGE_ROWS: u16 = 20;
const MAX_PAGES: u16 = 3;
const MAX_PAGE_BYTES: usize = 1024 * 1024;
const MAX_ARTISTS: usize = 16;
const DEADLINE: Duration = Duration::from_secs(3);

pub(crate) struct Listing {
    client: Result<Client, Error>,
}

impl Listing {
    pub(crate) fn new(client: Result<Client, Error>) -> Self {
        Self { client }
    }

    pub(crate) async fn read(&self, query: &str, limit: u16) -> Vec<SearchEntry> {
        let started = Instant::now();
        let mut songs = Vec::new();
        let result = tokio::time::timeout(DEADLINE, self.collect(query, limit, &mut songs))
            .await
            .unwrap_or(Err(Error::Deadline));
        tracing::debug!(
            event = "youtube_song_details_complete",
            outcome = result.map_or_else(|error| error.outcome(), |()| "complete"),
            songs = songs.len(),
            elapsed_ms = started.elapsed().as_millis() as u64
        );
        songs
    }

    async fn collect(
        &self,
        query: &str,
        limit: u16,
        songs: &mut Vec<SearchEntry>,
    ) -> Result<(), Error> {
        let mut question = json!({"query": query, "params": ONLY_SONGS});
        for _ in 0..limit.div_ceil(PAGE_ROWS).min(MAX_PAGES) {
            let answer = self.ask(question).await?;
            let Some(shelf) = shelf(&answer) else {
                break;
            };
            songs.extend(
                shelf["contents"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(row),
            );
            let Some(next) = shelf
                .pointer("/continuations/0/nextContinuationData/continuation")
                .and_then(Value::as_str)
            else {
                break;
            };
            question = json!({"continuation": next});
        }
        Ok(())
    }

    async fn ask(&self, mut question: Value) -> Result<Value, Error> {
        let client = self.client.as_ref().map_err(|error| *error)?;
        question["context"] = json!({"client": {
            "clientName": "WEB_REMIX", "clientVersion": CLIENT_VERSION, "hl": "en"
        }});
        let url = Url::parse(ENDPOINT).map_err(|_| Error::Unavailable)?;
        let response = client
            .json(&url, Bytes::from(question.to_string()))
            .await?;
        if response.status() != StatusCode::OK {
            return Err(Error::UpstreamRejected);
        }
        let mut body = response.into_body();
        let mut answer = Vec::new();
        while let Some(chunk) = body.next().await {
            let chunk = chunk.map_err(|_| Error::Unavailable)?;
            if chunk.len() > MAX_PAGE_BYTES - answer.len() {
                return Err(Error::InvalidResponse);
            }
            answer.extend_from_slice(&chunk);
        }
        serde_json::from_slice(&answer).map_err(|_| Error::InvalidResponse)
    }
}

fn shelf(answer: &Value) -> Option<&Value> {
    answer.pointer(NEXT_PAGE).or_else(|| {
        answer
            .pointer(FIRST_PAGE)?
            .as_array()?
            .iter()
            .find_map(|section| section.get("musicShelfRenderer"))
    })
}

fn row(content: &Value) -> Option<SearchEntry> {
    let row = content.get("musicResponsiveListItemRenderer")?;
    let id = row.pointer("/playlistItemData/videoId")?.as_str()?;
    let title = column(row, 0)?.iter().map(text).collect::<String>();
    let mut facts = column(row, 1)?.split(|run| text(run).trim() == "•");
    let credit = credit(facts.next()?)?;
    let duration = match facts.next_back()? {
        [run] => seconds(text(run)),
        _ => None,
    };
    let song = SearchEntry::song(id.to_owned(), title, credit, duration);
    song.clone().summary().is_ok().then_some(song)
}

fn column(row: &Value, index: usize) -> Option<&Vec<Value>> {
    row.get("flexColumns")?
        .get(index)?
        .pointer("/musicResponsiveListItemFlexColumnRenderer/text/runs")?
        .as_array()
}

fn credit(runs: &[Value]) -> Option<Credit> {
    let (linked, plain): (Vec<_>, Vec<_>) = runs.iter().partition(|run| is_artist(run));
    let separated = plain
        .iter()
        .all(|run| !text(run).chars().any(char::is_alphanumeric));
    if separated && (1..=MAX_ARTISTS).contains(&linked.len()) {
        let names = linked.into_iter().map(|run| text(run).trim().to_owned());
        return Some(Credit::Each(names.collect()));
    }
    let line = runs.iter().map(text).collect::<String>().trim().to_owned();
    (!line.is_empty()).then_some(Credit::Whole(line))
}

fn is_artist(run: &Value) -> bool {
    run.pointer("/navigationEndpoint/browseEndpoint/browseEndpointContextSupportedConfigs/browseEndpointContextMusicConfig/pageType")
        .and_then(Value::as_str)
        == Some("MUSIC_PAGE_TYPE_ARTIST")
}

fn text(run: &Value) -> &str {
    run["text"].as_str().unwrap_or_default()
}

fn seconds(clock: &str) -> Option<f64> {
    let parts = clock
        .split(':')
        .map(|part| part.parse::<u32>().ok())
        .collect::<Option<Vec<_>>>()?;
    if !(2..=3).contains(&parts.len()) {
        return None;
    }
    Some(
        parts
            .into_iter()
            .fold(0.0, |total, part| total * 60.0 + f64::from(part)),
    )
}
