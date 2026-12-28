use super::featured::connect;
use hito_core::test_support::featured_service::{Cover, FeaturedServer};
use hito_core::test_support::support;
use hito_core::{Error, UpdateAutomaticLookups};
use hito_plugin_sdk::Capability;

async fn searchable() -> FeaturedServer {
    FeaturedServer::with_capabilities(
        "org.hito.result-covers",
        "Owned search service",
        [Capability::Search, Capability::Artwork],
    )
    .await
}

#[tokio::test]
async fn a_page_of_result_covers_is_fetched_in_turn_and_remembered() {
    let server = searchable().await;
    let (_dir, hito, actor, _library, _music) = support::library("result-covers").await;
    let installation = connect(&hito, &actor, &server).await;
    let ids: Vec<_> = (0..12).map(|index| format!("result-{index}")).collect();
    for _ in 0..2 {
        let covers = futures_util::future::join_all(ids.iter().map(|id| {
            hito.catalog
                .result_artwork(&actor, &installation.id, installation.revision, id)
        }))
        .await;
        for cover in covers {
            assert_eq!(cover.unwrap().content_type, "image/png");
        }
    }
    let mut asked: Vec<_> = server
        .artwork_requests()
        .into_iter()
        .map(|request| {
            assert_eq!(request.body["entity"], "recording");
            request.body["provider_id"].as_str().unwrap().to_owned()
        })
        .collect();
    asked.sort();
    let mut expected = ids.clone();
    expected.sort();
    assert_eq!(asked, expected);
}

#[tokio::test]
async fn result_covers_follow_the_search_the_listener_made() {
    let server = searchable().await;
    let (_dir, hito, actor, _library, _music) = support::library("result-covers-consent").await;
    let installation = connect(&hito, &actor, &server).await;
    hito.artist_catalog
        .set_automatic_lookups(
            &actor,
            UpdateAutomaticLookups {
                automatic_artist_lookup: None,
                automatic_artwork: None,
                automatic_service_search: Some(false),
            },
        )
        .await
        .unwrap();
    assert!(
        hito.catalog
            .result_artwork(&actor, &installation.id, installation.revision, "result")
            .await
            .is_ok()
    );
}

#[tokio::test]
async fn result_covers_need_the_approved_capability_and_a_real_image() {
    let server = searchable().await;
    let plain = FeaturedServer::with_capabilities(
        "org.hito.result-without-covers",
        "Owned plain search",
        [Capability::Search],
    )
    .await;
    let (_dir, hito, actor, _library, _music) = support::library("result-covers-refused").await;
    let installation = connect(&hito, &actor, &server).await;
    let unapproved = connect(&hito, &actor, &plain).await;
    let cover = |id: &'static str, revision: i64, recording: &'static str| {
        let (hito, actor) = (&hito, &actor);
        let id = if id == "plain" {
            unapproved.id.clone()
        } else {
            installation.id.clone()
        };
        async move {
            hito.catalog
                .result_artwork(actor, &id, revision, recording)
                .await
        }
    };
    assert!(matches!(
        cover("plain", unapproved.revision, "result").await,
        Err(Error::Invalid(_))
    ));
    assert!(plain.artwork_requests().is_empty());
    assert!(matches!(
        cover("covers", installation.revision + 1, "result").await,
        Err(Error::Conflict(_))
    ));
    for bad in ["", "   ", "line\nbreak"] {
        assert!(matches!(
            cover("covers", installation.revision, bad).await,
            Err(Error::Invalid(_))
        ));
    }
    server.cover(Cover::Missing);
    assert!(matches!(
        cover("covers", installation.revision, "missing").await,
        Err(Error::NotFound)
    ));
    server.cover(Cover::Bytes(b"<html>".to_vec(), "image/png"));
    assert!(matches!(
        cover("covers", installation.revision, "page").await,
        Err(Error::Upstream(_))
    ));
}
