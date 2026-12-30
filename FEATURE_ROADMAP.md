# BrandPulse roadmap for better LinkedIn drafts

**Goal** — Help CEAT, KEC International, Zensar and Raychem RPG turn relevant news into accurate posts that sound like their teams and need fewer edits. A human approves every draft. BrandPulse never schedules or publishes it.

## Phase 1 — Improve drafts before approval

### Task 1. Check every claim before approval

- [ ] Highlight numbers, dates, quotes, comparisons, product claims and statements about company actions. Show the exact supporting passage beside each claim.
- [ ] Accept an article passage or a current, approved company fact as evidence. Reject claims supported only by a past marketing post.
- [ ] Block approval when evidence is missing or expired. Repeat checks after manual edits and AI rewrites. Ask a reviewer to confirm that the evidence supports the wording.

**Done when** adding “30% better wet grip” from an old advertisement blocks approval until the claim is removed or verified.

### Task 2. Catch repetition and copied wording

- [ ] Check for repeated sentences, vague claims, excessive hashtags and wording copied from the article or earlier posts.
- [ ] Compare drafts from the same story. Flag versions that only swap the company name.
- [ ] Highlight the specific wording and suggest a change. Preserve names, technical terms and attributed quotations.

**Done when** a copied paragraph and a company-name swap are flagged, while two distinct posts using the same necessary technical term pass.

### Task 3. Turn reviewer notes into a new version

- [ ] Let reviewers select a reason such as wrong tone, too long, weak relevance or missing evidence. Require a note for a rewrite.
- [ ] Generate a new version from the latest edited text, the review note and the same verified sources. Show the changes side by side and allow the reviewer to restore an earlier version.
- [ ] Save the original, revisions and final decision. Repeat the checks in Tasks 1 and 2 and return the draft for human approval.

**Done when** “Shorten this to 80 words and remove hashtags” produces a version of 80 words or fewer with no hashtags, preserves the facts and leaves the original available.

## Phase 2 — Verify improvements with all four teams

### Task 4. Run a separate blind writing study outside the app

- [ ] Each subsidiary should nominate a reviewer, sign off on its writing guide and provide 10–15 posts approved for reuse. Ask the reviewer to explain why two examples represent the brand particularly well.
- [ ] Validate keyword and hybrid search separately with real examples. Include a late correction and a story with no suitable examples. Aim for at least one useful result in the top three for 80% of eligible cases per business.
- [ ] Choose five stories for each business. For each story, generate one draft with retrieved posts and one without. Keep the article, facts, writing guide, model and settings identical.
- [ ] Randomize the order of each pair. Hide the method until the reviewer picks the better fit and rates the edits needed.
- [ ] Compare editing time and quality with the team's usual process. If search misses useful examples, adjust the ranking. If the drafts sound generic, refine the writing guide and prompt.

**Proposed target** — Across 40 drafts, each team prefers the version with examples in at least 4 of its 5 comparisons. At least 14 of the 20 drafts written with examples need only minor edits or none. Repeat on fresh stories before expanding.

### Task 5. Prepare the review process for a two-week trial

- [ ] Add sign-in and enforce business permissions for drafts, examples, decisions and direct links. Keep pending drafts visible even after 101 newer stories. Prevent conflicting decisions on the same version.
- [ ] Recheck changed articles even at the same URL. Hold affected drafts and warn previous approvers. Test a forecast updated to report fatalities.
- [ ] Count 48 hours from publication. Flag unknown dates for review. Rewrites must not extend the deadline.
- [ ] Check agreed topics every 15 minutes and email the assigned reviewer once per ready draft. Record failures and retry without duplicates.

**Done when** all four reviewers can access their own drafts, changed or expired stories cannot be approved, and alerts reach the intended reviewer.

### Task 6. Measure whether reviewers save time

- [ ] Report results by business and week. Include pending, expired and rejected drafts. Compare editing time and time to approval with the teams' existing process.
- [ ] Review rejected drafts and stopped stories twice a week. Assign each recurring problem to a task above.
- [ ] Pause the affected process if a sensitive story generates a draft or an unsupported claim is approved. Add a test before resuming.

| Measure | Suggested target for each business |
| --- | --- |
| Relevant drafts | At least 6 of 10 rated drafts |
| Approved drafts, including edited ones | At least 5 of 10 sent for review |
| Approved drafts with unsupported facts | Zero |
| Sensitive stories that produced drafts | Zero |
| Distinct useful stories | At least 3 per week |
| Time from discovery to email | Under 10 minutes, measured separately from news discovery delay |

**Done when** each team has reviewed its results and identified what to fix next. These targets are proposals, not measured outcomes.

## Phase 3 — Expand after the trial

- [ ] **Better story matching.** Use reviewer flags to improve matching rules. Test proposed rules against earlier decisions before enabling them.
- [ ] **Fewer repeated stories.** Group reports about the same event, keep every source link and highlight conflicting facts or important updates.
- [ ] **Additional subsidiaries.** Review results from all four current teams before adding Harrisons Malayalam. Confirm the remaining rollout plans with RPG.
- [ ] **More sources.** Try event calendars, industry awards, competitor news and permitted social media sources one at a time. Count how many useful stories each adds.
- [ ] **Extra review for RPG Life Sciences.** Start with company news only after its compliance team defines allowed topics, claim checks and who must review flagged content.

## Production readiness

- [ ] Save each story before writing begins. If one business's draft fails, retry only that draft.
- [ ] Keep approval decisions safe if the search library fails to update. Test restoring backups and rebuilding the library.
- [ ] Test several reviewers working at once. Use the results to decide whether to move from SQLite to PostgreSQL.
- [ ] Connect company sign-in, protect access keys and agree how long to keep records. Audit who can view records and verify that retired examples stay out of search results.
- [ ] Make sure instructions inside a news article cannot change the app's writing rules.
- [ ] Track failed searches, overdue reviews, missed emails, example quality and AI costs. Assign someone to handle alerts and test pausing searches while reviews continue.
- [ ] Add automated tests for changed articles, deadlines, permissions, evidence and retries. Repeat the writing test whenever the AI model or writing instructions change.
- [ ] Compare news and writing providers on coverage, quality, cost, speed and data permissions before expanding.
