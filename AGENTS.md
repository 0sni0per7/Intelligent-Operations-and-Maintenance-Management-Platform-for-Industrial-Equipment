# Project Instructions

## Report File Placement

- Store project-level macro documents under `项目报告/项目总览与计划/`.
- Macro documents include the project total memory, roadmaps, phase plans and milestones, cross-module architecture reviews, and global acceptance reports.
- Store task-level reports, analyses, audits, design documents, and implementation reports under `项目报告/<YYYY-MM>/`.
- Store weekly stage summaries and batch decision summaries under the corresponding `项目报告/<YYYY-MM>/` directory.
- Determine `<YYYY-MM>` from the current date in the `Asia/Shanghai` time zone.
- Create the monthly directory automatically when it does not exist.
- Do not create new `DAY*.md` files or other report artifacts in the repository root.
- Preserve the user-requested report filename, but place it inside the correct macro or monthly directory.
- Keep source code, migrations, tests, and configuration in their normal project locations.

Example: a report generated on 2026-11-13 must be written to:

`项目报告/2026-11/<REPORT_NAME>.md`

Example: the current project total memory must be stored under:

`项目报告/项目总览与计划/<PROJECT_MEMORY_NAME>.md`
