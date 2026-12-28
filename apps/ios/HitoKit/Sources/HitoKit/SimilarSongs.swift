import Foundation

public actor SimilarSongs {
    struct ServiceTrack: Decodable, Sendable {
        let installationId: String
        let installationRevision: Int
        let providerRecordingId: String

        enum CodingKeys: String, CodingKey {
            case installationId = "installation_id"
            case installationRevision = "installation_revision"
            case providerRecordingId = "provider_recording_id"
        }
    }

    struct Radio: Decodable, Sendable {
        let tracks: [Track]
        let serviceTracks: [ServiceTrack]

        enum CodingKeys: String, CodingKey {
            case tracks
            case serviceTracks = "service_tracks"
        }
    }

    struct Start: Encodable, Sendable {
        let heard: [String]
    }

    public static let lookahead = 3
    static let remembered = 400
    static let failuresInARow = 3
    static let busyWaits = 10

    private let api: HitoAPI
    private let seed: String
    private let busyWait: Duration
    private var heard: [String]
    private var services: [ServiceTrack] = []

    public init(api: HitoAPI, seed: String, busyWait: Duration = .seconds(3)) {
        self.api = api
        self.busyWait = busyWait
        self.seed = seed
        heard = [seed]
    }

    public func next() async throws -> [Track] {
        if let saved = try await fromServices() { return [saved] }
        let radio: Radio
        do {
            radio = try await api.post(["api", "v1", "recordings", seed, "radio"], body: Start(heard: heard), as: Radio.self)
        } catch HitoAPI.Problem.refused(404), HitoAPI.Problem.refused(405) {
            return []
        }
        services = radio.serviceTracks
        if !radio.tracks.isEmpty {
            keep(radio.tracks)
            return radio.tracks
        }
        return try await fromServices().map { [$0] } ?? []
    }

    private func fromServices() async throws -> Track? {
        var failures = 0
        var busy = 0
        while !services.isEmpty {
            let found = services.removeFirst()
            do {
                let track = try await Plugins(api: api).adopt(found.installationId, revision: found.installationRevision, result: found.providerRecordingId)
                failures = 0
                guard track.available, !heard.contains(track.id) else { continue }
                keep([track])
                return track
            } catch let problem as HitoAPI.Problem where problem == .signedOut || problem == .locked {
                throw problem
            } catch HitoAPI.Problem.providerBusy where busy < Self.busyWaits {
                services.insert(found, at: 0)
                busy += 1
                try await Task.sleep(for: busyWait)
            } catch {
                try Task.checkCancellation()
                failures += 1
                if failures >= Self.failuresInARow { throw error }
            }
        }
        return nil
    }

    private func keep(_ tracks: [Track]) {
        heard = Array((heard + tracks.map(\.id)).suffix(Self.remembered))
    }

    static func key(_ account: String) -> String { "app.hito.similar-songs.\(account)" }

    public static func enabled(defaults: UserDefaults = .standard, account: String) -> Bool {
        defaults.string(forKey: key(account)) != "off"
    }

    public static func setEnabled(_ on: Bool, defaults: UserDefaults = .standard, account: String) {
        defaults.set(on ? "on" : "off", forKey: key(account))
    }

    public static func clearPreference(defaults: UserDefaults = .standard, account: String) {
        defaults.removeObject(forKey: key(account))
    }
}
