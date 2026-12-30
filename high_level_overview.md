# RPG BrandPulse — Project Overview

## What this document explains

This document walks through BrandPulse from the marketing team's point of view: the problem it addresses, how a reviewer would use it, what happens behind the scenes, and what the first version needs to include.

## 1. The problem

A news story, trend, award, or competitor announcement can create a short-lived opportunity for a useful marketing response. Today, someone has to notice it, decide whether it matters to their business, write something suitable, and get it reviewed. By the time that happens, the moment may have passed.

There is another challenge: RPG businesses have different audiences and ways of communicating. One general-purpose post is unlikely to work for all of them.

**BrandPulse is intended to help teams respond sooner by preparing a separate, business-specific draft for a timely story.** It uses each business's approved past content and writing guidance to help shape its draft.

## 2. How I would use BrandPulse

As a marketing reviewer, I open my business's review list and see drafts that may be useful. For each one, I can:

1. Read the original story and open its source link.
2. See why BrandPulse thought the story might matter to my business.
3. Review the draft and the approved examples that helped guide it.
4. Edit the wording, approve it, ask for changes, or reject it.

My decision is recorded for the team. **Approving a draft in BrandPulse does not publish or schedule it.** My team continues to use its existing process to publish content.

Someone managing the pilot can also add approved writing examples, choose the news feeds to watch, and check whether stories were processed successfully.

## 3. Example: one story, different drafts

Suppose BrandPulse finds an early monsoon forecast. It may identify several businesses that could use the story, then prepare a different draft for each:

- **CEAT:** A consumer-friendly post about tyre safety in wet conditions.
- **KEC International:** A business-focused note about infrastructure resilience.
- **Zensar:** A technical thought-leadership post about AI or digital transformation.
- **Raychem RPG:** A technically grounded post about electrical or energy infrastructure.
- **Harrisons Malayalam:** A story about estate resilience and climate adaptation.

The story is shared, but the audience, point of view, and writing examples are different for each business.

## 4. How the system fits together

The first version uses React, FastAPI, LangGraph, SQLite, and Chroma. Each has a specific job:

| Part | Its job |
|---|---|
| **React** | The website where reviewers see stories, read drafts, make edits, and record decisions. |
| **FastAPI** | The service that connects the website to the rest of the system and handles requests. |
| **LangGraph** | Coordinates the steps that take a story from discovery to a draft in the right review list. |
| **SQLite** | Stores the main application records: businesses, feeds, stories, drafts, review decisions, and activity. |
| **Chroma** | Searches approved writing examples and finds ones that are relevant to a story and business. |
| **News/RSS checker** | Checks a selected news feed for new stories and sends them into the system. |

BrandPulse may use a language model to help assess stories and prepare drafts. The specific model has not been chosen yet.

```mermaid
flowchart LR
    News[Selected news feed] --> Watcher[Checks for new stories]
    Watcher --> Backend[FastAPI backend]
    Backend --> Agent[LangGraph coordinates steps]
    Agent --> Match[Finds businesses that may care]
    Match --> Search[Chroma finds that business's approved examples]
    Search --> Draft[Prepares a separate draft]
    Draft --> Records[(SQLite saves story, draft, and status)]
    Records --> Backend
    Backend --> Website[React review website]
    Website --> Reviewer[Marketing reviewer]
    Reviewer --> Website
```

In everyday terms: **a story comes in, BrandPulse prepares suggestions, and a person decides what happens next.**

## 5. What we build in each part

### Website — React

The website gives each reviewer a clear place to work. It should include:

- A review list showing drafts for the reviewer's business.
- A draft page with the original story, the source link, the reason it was selected, and the proposed text.
- The approved writing examples used to guide the draft, plus any warnings.
- Actions to edit, approve, ask for changes, or reject.
- An activity page for stories handled and items that need attention.
- A simple setup page for authorized users to add approved examples and writing guidance.

### Backend service — FastAPI

FastAPI receives requests from the website and performs the requested work. It should provide ways to:

- List stories and drafts, and show a draft with its source and supporting examples.
- Save edits and record review decisions.
- Add approved writing material for a business.
- Start the story-processing steps and report their status.
- Return clear errors if an action cannot be completed.

The website talks to FastAPI; it does not connect directly to SQLite or Chroma.

### Story processing — LangGraph

LangGraph coordinates the work in a controlled order:

1. Check and save a new story.
2. Decide which pilot businesses may find it useful.
3. For each selected business, ask Chroma for relevant approved writing examples.
4. Prepare a distinct draft using the story and that business's examples.
5. Run the required checks and save the draft for human review.
6. Record what happened, including any problem that needs attention.

One story can produce drafts for more than one business. Each draft is prepared and tracked separately.

### Main application records — SQLite

SQLite stores the information the website needs to show current status and history:

| Information | Examples |
|---|---|
| Businesses | Name, writing guidance, and whether the business is in the pilot. |
| News feeds | Feed address, whether it is enabled, and when it was last checked. |
| Stories | Headline, source link, summary, date, and processing status. |
| Writing material details | Business, title, approval status, and source document. |
| Drafts | Draft text, related story, business, and review status. |
| Review decisions | Reviewer, decision, note, and date. |
| Checks and activity | Warnings, processing progress, and errors. |

### Writing-example search — Chroma

Chroma holds searchable pieces of approved past content and writing guidance. Each piece is labeled with its business and source document.

When BrandPulse prepares a draft, it searches Chroma for relevant examples from **that business only**. It passes those examples to the writing step and keeps track of which ones were used, so the reviewer can see what guided the draft.

This approach is sometimes called **RAG**: find relevant, approved material first, then use it to help write. The important point is that each draft is guided by its own business's material, rather than a generic style.

## 6. What happens from story to review

Here is the complete journey:

1. The news checker finds a new story in the selected feed.
2. The system checks whether it has already handled that story.
3. LangGraph considers which pilot businesses may care about it.
4. Chroma finds approved examples for each selected business.
5. The writing step prepares a separate draft for each selected business.
6. Required checks run. For RPG Life Sciences, an extra check looks for potentially risky claims.
7. SQLite stores each draft and its status; the draft appears in the right team's review list.
8. A reviewer reads it, makes changes if needed, and records a decision.

If a step fails, the system should show that it needs attention instead of suggesting that a draft is ready. If no business seems like a good fit, the system can record that and create no drafts.

## 7. People stay in control

- Every draft goes to a human reviewer.
- BrandPulse will not have permission to publish or schedule posts.
- Automated warnings help reviewers notice possible issues; they do not prove that content is safe.
- RPG Life Sciences drafts get an additional computer check, but the appropriate people still make the final compliance decision.
- Each business's writing examples and drafts must remain separate from other businesses' material.

## 8. Suggested first version

The current working pilot includes four businesses:

- **Businesses:** CEAT, KEC International, Zensar, and Raychem RPG.
- **Source:** One news/RSS feed.
- **Writing material:** Approved examples and guidance for each business.
- **Review:** Draft suggestions go alongside the existing process for two weeks.
- **Learning:** Reviewers give feedback on relevance, writing style, and how much editing was needed.

The goal is to learn whether the drafts are useful before adding more businesses or information sources.

## 9. Suggested build order

1. Confirm the pilot businesses, feed, reviewers, and approved sample content.
2. Build the React review list and draft details page.
3. Build FastAPI operations and SQLite records for stories, drafts, and review decisions.
4. Add Chroma to organize and search approved writing examples separately for each business.
5. Add the news checker and LangGraph steps to prepare drafts for review.
6. Run the two-week pilot alongside the current process and improve the system using reviewer feedback.

## 10. Decisions to confirm

- The broader proposal names six businesses: CEAT, KEC International, Harrisons Malayalam, Zensar, RPG Life Sciences, and Raychem RPG. The current pilot includes CEAT, KEC International, Zensar, and Raychem RPG.
- Which news/RSS feed should the pilot watch, and how often?
- Who will review drafts for each pilot business?
- What approved past content and writing guidance can each team provide?
- What should the extra Life Sciences check look for, and who makes the final compliance decision?
- Which language model should help assess stories and prepare drafts?
- Who should be able to see and review each business's drafts?
- How will the team decide whether the pilot is useful?

## Short glossary

- **LangGraph:** The coordinator that moves a story through the agreed steps.
- **SQLite:** The small database that remembers the application's main records.
- **Chroma:** The search tool that finds writing examples related to a story.
- **RAG:** Finding approved examples first and using them to guide a draft.
- **Pilot:** A small first trial to learn what works before expanding.
