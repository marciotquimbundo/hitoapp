use super::featured::{connect, image, start};
use crate::support::call;
use axum::http::StatusCode;
use hito_core::test_support::featured_service::{Cover, FeaturedServer};
use hito_plugin_sdk::Capability;
use serde_json::json;

#[tokio::test]
async fn a_result_cover_is_authenticated_checked_and_private_to_the_connection_owner() {
    let setup = start().await;
    let server = FeaturedServer::with_capabilities(
        "org.hito.result-covers",
        "Owned search service",
        [Capability::Search, Capability::Artwork],
    )
    .await;
    let installation = connect(&setup, &server).await;
    let base = format!("/api/v1/plugins/{}/recording-artwork", installation.id);
    let path = format!("{base}?revision={}&recording=result", installation.revision);

    assert_eq!(
        image(&setup.app, None, &path).await.0,
        StatusCode::UNAUTHORIZED
    );
    let (status, kind, bytes) = image(&setup.app, Some(&setup.token), &path).await;
    assert_eq!((status, kind.as_str()), (StatusCode::OK, "image/png"));
    assert!(bytes.starts_with(b"\x89PNG"));

    for bad in [
        "",
        "?revision=1",
        "?recording=result",
        "?revision=x&recording=a",
    ] {
        assert_eq!(
            image(&setup.app, Some(&setup.token), &format!("{base}{bad}"))
                .await
                .0,
            StatusCode::BAD_REQUEST,
            "{bad}"
        );
    }
    let stale = format!(
        "{base}?revision={}&recording=result",
        installation.revision + 1
    );
    assert_eq!(
        image(&setup.app, Some(&setup.token), &stale).await.0,
        StatusCode::CONFLICT
    );
    server.cover(Cover::Missing);
    let missing = format!("{base}?revision={}&recording=other", installation.revision);
    assert_eq!(
        image(&setup.app, Some(&setup.token), &missing).await.0,
        StatusCode::NOT_FOUND
    );

    let member = json!({"username": "listener", "password": "result listener password"});
    call(
        &setup.app,
        "POST",
        "/api/v1/users",
        member.clone(),
        Some(&setup.token),
    )
    .await;
    let (_, session) = call(&setup.app, "POST", "/api/v1/login", member, None).await;
    assert_eq!(
        image(&setup.app, session["token"].as_str(), &path).await.0,
        StatusCode::NOT_FOUND
    );
}
