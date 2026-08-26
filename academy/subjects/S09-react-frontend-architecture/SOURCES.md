> Bibliography / allowlist only. Teaching content lives in `notes/` — do not assign external reading as the lesson.

# S09 — Research sources

Hierarchy used for v0.2 frontend faculty (2026-08-26):

## 1. Formal / official

| Source | Why |
|--------|-----|
| [React.dev — Managing State](https://react.dev/learn/managing-state) | Official: lifting state, single source of truth |
| [React.dev — Thinking in React](https://react.dev/learn/thinking-in-react) | Official workflow: minimal state, computed values |
| [React.dev — Sharing State](https://react.dev/learn/sharing-state-between-components) | Lift to common parent |

## 2. Established engineering practice

| Source | Why |
|--------|-----|
| Industry consensus 2024–2026: server state ≠ client state (TanStack Query / SWR era) | Caching, refetch, invalidation are not Redux jobs — treat as principle, library is convention |
| [Developer Way — React state management 2025](https://www.developerway.com/posts/react-state-management-2025) | Clear remote-state vs UI-state split |

## 3. Judgment library (kit)

- Module 14 — Laws of Frontend Systems (`assets/learning/module-14-*`)

## Non-goals for kit law

- Mandating TanStack Query, Zustand, Redux, or Next.js App Router
