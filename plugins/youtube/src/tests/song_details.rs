use super::upstream::{Host, Reply};
use crate::{Config, Service};
use axum::{
    body::Body,
    http::{Request, StatusCode},
};
use hito_plugin_sdk::SearchPage;
use hito_testkit::logs::LogCapture;
use http_body_util::BodyExt;
use serde_json::{Value, json};
use std::{fs, os::unix::fs::PermissionsExt};
use tower::ServiceExt;
use tracing::instrument::WithSubscriber;
use tracing_subscriber::prelude::*;

const HOST: &str = "music.youtube.com";
const QUERY: &str = "private-search-query-sentinel";

fn linked(name: &str, page: &str) -> Value {
    json!({"text": name, "navigationEndpoint": {"browseEndpoint": {
        "browseId": "owned", "browseEndpointContextSupportedConfigs": {
            "browseEndpointContextMusicConfig": {"pageType": page}}}}})
}

fn artist(name: &str) -> Value {
    linked(name, "MUSIC_PAGE_TYPE_ARTIST")
}

fn plain(text: &str) -> Value {
    json!({"text": text})
}

fn row(id: &str, runs: Vec<Value>) -> Value {
    json!({"musicResponsiveListItemRenderer": {
    "playlistItemData": {"videoId": id},
    "flexColumns": [
        {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": format!("Listed {id}")}]}}},
        {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": runs}}}
    ]}})
}

fn first_page(rows: Vec<Value>, next: Option<&str>) -> Value {
    json!({"contents": {"tabbedSearchResultsRenderer": {"tabs": [{"tabRenderer": {"content": {
    "sectionListRenderer": {"contents": [
        {"itemSectionRenderer": {}},
        {"musicShelfRenderer": shelf(rows, next)}
    ]}}}}]}}})
}

fn shelf(rows: Vec<Value>, next: Option<&str>) -> Value {
    json!({"contents": rows, "continuations": next.map(|token| {
        json!([{"nextContinuationData": {"continuation": token}}])
    })})
}

async fn search(entries: Value, replies: Vec<Reply>, limit: u16) -> (SearchPage, Host, LogCapture) {
    let directory = tempfile::tempdir().unwrap();
    let executable = directory.path().join("owned-yt-dlp");
    fs::write(&executable, include_str!("../fixtures/music-search.sh")).unwrap();
    fs::set_permissions(&executable, fs::Permissions::from_mode(0o700)).unwrap();
    fs::write(
        directory.path().join("search.json"),
        json!({"entries": entries}).to_string(),
    )
    .unwrap();
    let host = Host::start(HOST, replies).await;
    let service = Service::with_media_client(Config { executable }, host.client());
    let logs = LogCapture::unbounded();
    let captured = logs.clone();
    let dispatch = tracing::Dispatch::new(
        tracing_subscriber::registry()
            .with(tracing_subscriber::filter::LevelFilter::DEBUG)
            .with(
                tracing_subscriber::fmt::layer()
                    .json()
                    .with_writer(move || captured.clone()),
            ),
    );
    let response = service
        .router()
        .oneshot(
            Request::post("/v1/search")
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({"query": QUERY, "cursor": null, "limit": limit}).to_string(),
                ))
                .unwrap(),
        )
        .with_subscriber(dispatch)
        .await
        .unwrap();
    assert_eq!(response.status(), StatusCode::OK);
    let bytes = response.into_body().collect().await.unwrap().to_bytes();
    let page: SearchPage = serde_json::from_slice(&bytes).unwrap();
    page.validate(limit).unwrap();
    service.shutdown().await.unwrap();
    (page, host, logs)
}

fn bare(ids: &[&str]) -> Value {
    ids.iter()
        .map(|id| json!({"id": id, "title": format!("Owned {id}")}))
        .collect()
}

#[tokio::test]
async fn songs_come_from_the_music_listing_with_their_artists_and_length() {
    let rows = vec![
        row(
            "HitoSong001",
            vec![
                artist("Owned singer"),
                plain(" & "),
                artist("Owned guest"),
                plain(" • "),
                linked("Owned album", "MUSIC_PAGE_TYPE_ALBUM"),
                plain(" • "),
                plain("2:59"),
            ],
        ),
        row(
            "HitoSong002",
            vec![
                artist("Owned singer"),
                plain(" & Unlinked guest"),
                plain(" • "),
                plain("1:02:03"),
            ],
        ),
        row(
            "HitoSong003",
            vec![
                plain("Unlinked singer"),
                plain(" • "),
                plain("Not a length"),
            ],
        ),
        row(
            "HitoSong009",
            vec![artist("Someone else"), plain(" • "), plain("1:00")],
        ),
    ];
    let (page, host, logs) = search(
        bare(&["HitoSong004", "HitoSong003", "HitoSong002", "HitoSong001"]),
        vec![Reply::json(&first_page(rows, None))],
        20,
    )
    .await;
    let found: Vec<_> = page
        .items
        .iter()
        .map(|item| (item.id.as_str(), item.artist.as_str(), item.duration_ms))
        .collect();
    assert_eq!(
        found,
        [
            ("HitoSong001", "Owned singer, Owned guest", Some(179_000)),
            (
                "HitoSong002",
                "Owned singer & Unlinked guest",
                Some(3_723_000)
            ),
            ("HitoSong003", "Unlinked singer", None),
            ("HitoSong009", "Someone else", Some(60_000)),
            ("HitoSong004", "Unknown artist", None),
        ]
    );
    assert_eq!(page.items[0].title, "Owned HitoSong001");
    assert_eq!(page.items[3].title, "Listed HitoSong009");
    assert_eq!(
        page.items[0]
            .artists
            .iter()
            .map(|credit| credit.name.as_str())
            .collect::<Vec<_>>(),
        ["Owned singer", "Owned guest"]
    );

    let received = host.requests();
    assert_eq!(received.len(), 1);
    assert_eq!(received[0].method, "POST");
    assert_eq!(received[0].target, "/youtubei/v1/search?prettyPrint=false");
    assert_eq!(received[0].headers["content-type"], "application/json");
    assert!(!received[0].headers.contains_key("cookie"));
    let asked: Value = serde_json::from_slice(&received[0].body).unwrap();
    assert_eq!(asked["query"], QUERY);
    assert!(!logs.text().contains(QUERY));
    assert!(!logs.text().contains("Owned singer"));
}

#[tokio::test]
async fn longer_searches_follow_the_listing_to_its_next_page() {
    let song = |id: &str, name: &str| row(id, vec![artist(name), plain(" • "), plain("0:30")]);
    let (page, host, _) = search(
        bare(&["HitoSong001", "HitoSong002"]),
        vec![
            Reply::json(&first_page(
                vec![song("HitoSong001", "First page singer")],
                Some("owned-next"),
            )),
            Reply::json(&json!({"continuationContents": {"musicShelfContinuation":
                shelf(vec![song("HitoSong002", "Second page singer")], Some("owned-last"))}})),
        ],
        40,
    )
    .await;
    assert_eq!(page.items[0].artist, "First page singer");
    assert_eq!(page.items[1].artist, "Second page singer");
    let received = host.requests();
    assert_eq!(received.len(), 2);
    let asked: Value = serde_json::from_slice(&received[1].body).unwrap();
    assert_eq!(asked["continuation"], "owned-next");
    assert!(asked.get("query").is_none());
}

#[tokio::test]
async fn an_unusable_listing_leaves_the_search_results_as_they_were() {
    let hostile = vec![row(
        "HitoSong001",
        vec![artist("Owned\u{7}singer"), plain(" • "), plain("1:00")],
    )];
    for reply in [
        Reply::raw("403 Forbidden", &[], b""),
        Reply::raw("200 OK", &[("Content-Type", "text/html")], b"<html>"),
        Reply::json(&json!({"contents": []})),
        Reply::json(&first_page(hostile, None)),
        Reply::raw("200 OK", &[], &vec![b' '; 1024 * 1024 + 1]),
    ] {
        let (page, _, _) = search(bare(&["HitoSong001"]), vec![reply], 20).await;
        assert_eq!(page.items.len(), 1);
        assert_eq!(page.items[0].artist, "Unknown artist");
        assert_eq!(page.items[0].duration_ms, None);
    }
}

#[tokio::test]
async fn details_the_extractor_already_supplied_are_kept() {
    let rows = vec![row(
        "HitoSong001",
        vec![artist("Listing singer"), plain(" • "), plain("1:00")],
    )];
    let (page, _, _) = search(
        json!([{"id": "HitoSong001", "title": "Owned", "artist": "Extractor singer", "duration": 12.5}]),
        vec![Reply::json(&first_page(rows, None))],
        20,
    )
    .await;
    assert_eq!(page.items[0].artist, "Extractor singer");
    assert_eq!(page.items[0].duration_ms, Some(12_500));
}
