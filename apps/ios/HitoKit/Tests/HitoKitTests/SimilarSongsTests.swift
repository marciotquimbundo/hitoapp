import Foundation
import Testing
@testable import HitoKit

@Suite struct SimilarSongsTests {
    let address = try! ServerAddressInput(parsing: "http://192.168.1.20:8080").candidates[0]

    func recording(_ id: String, available: Bool = true) -> String {
        #"{"id":"\#(id)","library_id":"l1","title":"Song \#(id)","inherited_title":"Song","inherited_artist":"Band","artist":"Band","duration_ms":200000,"available":\#(available),"plays_from_services":false,"liked":false,"album":null,"release_id":null}"#
    }

    func songs(_ fake: FakeServer) -> SimilarSongs {
        SimilarSongs(api: HitoAPI(address: address, token: "session-token-1", session: fake.session), seed: "r1")
    }

    @Test func libraryTracksComeAsOneBatch() async throws {
        let fake = FakeServer(routes: ["POST /api/v1/recordings/r1/radio": .json(200, #"{"tracks":[\#(recording("r2")),\#(recording("r3"))],"service_tracks":[]}"#)])
        #expect(try await songs(fake).next().map(\.id) == ["r2", "r3"])
    }

    @Test func serviceTracksAreSavedOneAtATimeAsTheyAreNeeded() async throws {
        let fake = FakeServer(routes: [
            "POST /api/v1/recordings/r1/radio": .json(200, #"{"tracks":[],"service_tracks":[{"installation_id":"p1","installation_revision":2,"provider_recording_id":"a"},{"installation_id":"p1","installation_revision":2,"provider_recording_id":"b"}]}"#),
            "POST /api/v1/plugins/p1/recordings": .json(200, recording("s1")),
        ])
        #expect(try await songs(fake).next().map(\.id) == ["s1"])
    }

    @Test func aBusyServiceIsAskedAgainForTheSameSong() async throws {
        let busy = FakeServer.Answer.json(409, #"{"error":"Busy","code":"provider_busy"}"#)
        let fake = FakeServer(routes: [
            "POST /api/v1/recordings/r1/radio": .json(200, #"{"tracks":[],"service_tracks":[{"installation_id":"p1","installation_revision":2,"provider_recording_id":"a"}]}"#),
            "POST /api/v1/plugins/p1/recordings": .sequence([busy, busy, busy, busy, .json(200, recording("s1"))]),
        ])
        let songs = SimilarSongs(api: HitoAPI(address: address, token: "session-token-1", session: fake.session), seed: "r1", busyWait: .zero)
        #expect(try await songs.next().map(\.id) == ["s1"])
    }

    @Test func aServerWithoutSimilarSongsEndsTheQueueQuietly() async throws {
        let fake = FakeServer(routes: ["POST /api/v1/recordings/r1/radio": .json(404, #"{"error":"Not found"}"#)])
        #expect(try await songs(fake).next().isEmpty)
    }

    @Test func theChoiceIsOnUntilTurnedOffAndBelongsToOneAccount() {
        let defaults = UserDefaults(suiteName: "similar-songs-tests-\(UUID().uuidString)")!
        #expect(SimilarSongs.enabled(defaults: defaults, account: "a1"))
        SimilarSongs.setEnabled(false, defaults: defaults, account: "a1")
        #expect(!SimilarSongs.enabled(defaults: defaults, account: "a1"))
        #expect(SimilarSongs.enabled(defaults: defaults, account: "a2"))
        SimilarSongs.clearPreference(defaults: defaults, account: "a1")
        #expect(SimilarSongs.enabled(defaults: defaults, account: "a1"))
    }
}
