import Foundation

enum TrackPolicy {
    nonisolated static func clean(_ title: String) -> String {
        title.replacingOccurrences(of: #"(?i)\s*[\[(]\s*(?:official\s+)?(?:music video|audio|video|lyrics?|lyric video|visualizer|hd|4k)\s*[\])]"#, with: "", options: .regularExpression).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    nonisolated static func key(_ title: String) -> String {
        clean(title).folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "en_US_POSIX"))
            .components(separatedBy: CharacterSet.alphanumerics.inverted).joined()
    }

    nonisolated static func searchable(_ title: String) -> Bool {
        let t = key(title)
        return !t.isEmpty && t != "unknowntitle" && !(t.count >= 24 && t.allSatisfy { $0.isHexDigit })
    }

    // Evidence score, not a statistical probability. Zero rejects a candidate.
    nonisolated static func score(_ title: String, _ artist: String, _ ms: Int,
                                  _ remote: String, _ performer: String, _ length: Int?) -> Int {
        guard searchable(title), !key(artist).isEmpty, key(artist) != "unknownartist" else { return 0 }
        let forward = key(title) == key(remote) && key(artist) == key(performer)
        let reverse = key(artist) == key(remote) && key(title) == key(performer)
        guard forward || reverse else { return 0 }
        guard let length, length > 0, ms > 0 else { return forward ? 80 : 0 }
        guard abs(ms - length) <= 4000 else { return 0 }
        return forward ? 100 : 90
    }
}
