//
//  TodoItem.swift
//  OpenCodeClient
//

import Foundation

nonisolated struct TodoItem: Codable, Identifiable, Hashable, Sendable {
    let content: String
    let status: String
    let priority: String
    let id: String

    var isCompleted: Bool {
        status == "completed" || status == "cancelled"
    }
}
