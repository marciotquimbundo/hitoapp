use super::artwork::image_response;
use crate::{
    auth::Account,
    error::{ApiResult, ErrorResponse},
    extract::QueryParams,
};
use axum::{
    extract::{Path, State},
    response::Response,
};
use hito_core::Services;
use serde::Deserialize;
use utoipa::IntoParams;

#[derive(Deserialize, IntoParams)]
#[serde(deny_unknown_fields)]
#[into_params(parameter_in = Query)]
pub struct ResultArtworkQuery {
    revision: i64,
    recording: String,
}

#[utoipa::path(get, path = "/api/v1/plugins/{id}/recording-artwork", operation_id = "result_artwork",
    params(("id" = String, Path), ResultArtworkQuery),
    security(("session" = []), ("bearer" = [])), responses(
    (status = 200, description = "Cover of a search result from the approved connection",
        content(("image/png"), ("image/jpeg")),
        headers(("Cache-Control" = String, description = "private, no-store"))),
    (status = 400, body = ErrorResponse), (status = 401, body = ErrorResponse),
    (status = 403, body = ErrorResponse), (status = 404, body = ErrorResponse),
    (status = 409, body = ErrorResponse), (status = 500, body = ErrorResponse),
    (status = 502, body = ErrorResponse),
))]
pub async fn artwork(
    State(services): State<Services>,
    Account(actor): Account,
    Path(id): Path<String>,
    QueryParams(query): QueryParams<ResultArtworkQuery>,
) -> ApiResult<Response> {
    let cover = services
        .catalog
        .result_artwork(&actor, &id, query.revision, &query.recording)
        .await?;
    image_response(Some(cover))
}
