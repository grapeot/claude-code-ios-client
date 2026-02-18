//
//  Session.swift
//  OpenCodeClient
//

import Foundation

nonisolated struct Session: Codable, Identifiable, Sendable {
    let id: String
    let slug: String
    let projectID: String
    let directory: String
    let parentID: String?
    let title: String
    let version: String
    let time: TimeInfo
    let share: ShareInfo?
    let summary: SummaryInfo?

    struct TimeInfo: Codable {
        let created: Int
        let updated: Int
    }

    struct ShareInfo: Codable {
        let url: String
    }

    struct SummaryInfo: Codable {
        let additions: Int
        let deletions: Int
        let files: Int
    }
}

nonisolated struct SessionStatus: Codable, Sendable {
    let type: String // "idle" | "busy" | "retry"
    let attempt: Int?
    let message: String?
    let next: Int?
}
