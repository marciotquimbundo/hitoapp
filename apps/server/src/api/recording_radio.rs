use crate::{
    auth::Account,
    error::{ApiResult, ErrorResponse},
    extract::JsonBody,
};
use axum::{
    Json,
    extract::{Path, State},
};
use hito_core::{RecordingRadio, Services, StartRecordingRadio};
use std::time::Instant;
use uuid::Uuid;

#[utoipa::path(post, path = "/api/v1/recordings/{id}/radio", operation_id = "recording_radio",
    description = "Returns songs to play after this recording, in play order: random available recordings of the same genre, similar artists and the same artist. When the library has few, service_tracks lists songs from connected services that the client saves before playing. Podcast episodes and audiobook chapters return no songs.",
    params(("id" = String, Path)), request_body = StartRecordingRadio, security(("session" = []), ("bearer" = [])), responses(
    (status = 200, body = RecordingRadio, headers(("Cache-Control" = String, description = "private, no-store"))),
    (status = 400, body = ErrorResponse), (status = 401, body = ErrorResponse),
    (status = 403, body = ErrorResponse), (status = 404, body = ErrorResponse),
    (status = 422, body = ErrorResponse), (status = 423, body = ErrorResponse),
    (status = 500, body = ErrorResponse),
))]
#[tracing::instrument(level = "debug", skip_all, fields(operation = "http_recording_radio", request_id = %Uuid::new_v4()))]
pub async fn start(
    State(services): State<Services>,
    Account(actor): Account,
    Path(id): Path<String>,
    JsonBody(request): JsonBody<StartRecordingRadio>,
) -> ApiResult<Json<RecordingRadio>> {
    let started = Instant::now();
    let result = services
        .artist_catalog
        .recording_radio(&actor, &id, request)
        .await;
    tracing::debug!(
        outcome = result
            .as_ref()
            .map_or_else(|error| error.code(), |_| "returned"),
        elapsed_ms = started.elapsed().as_millis() as u64,
        "Recording radio HTTP request completed"
    );
    Ok(Json(result?))
}
