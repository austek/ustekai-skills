---
name: to-questionnaire
description: >-
  Turn an unresolved decision into a Markdown questionnaire to extract missing knowledge from a recipient async or in a meeting.
  Use when the user types /to-questionnaire because a decision is blocked on someone else's knowledge.
disable-model-invocation: true
---

> Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see `THIRD-PARTY-LICENSES.md`.

# Questionnaire Generation

Create a Markdown questionnaire to extract missing knowledge from a recipient. **Interview the user about the *send*, not the subject.**

## Workflow
1. **Who?** Ask for the recipient's role, expertise, and relationship to the user (sets tone and context depth).
2. **What?** Ask for the specific decisions/facts the user needs back (sets the content).
3. **Logistics**: Ask for the decision the answers feed, how they will be used, the deadline, and the name to put on the From line. Leave a field out rather than invent it.
4. **Write**: Draft the document to `${CLAUDE_CONFIG_DIR:-~/.claude}/scratches/questionnaire/to-questionnaire-<slug>.md` (slug derived from topic) unless the user names another path. If the file exists, ask before overwriting. Ensure every item from Step 2 is covered. Report the resolved file path.

## Document Structure
Order questions most-important-first. Group under `##` themes if numerous. 

<questionnaire-template>

# <Questionnaire Title>

**Purpose:** <Why this exists — the decision it's riding on>
**From:** <User> | **To:** <Recipient> | **Usage:** <How answers will be used>

## Context
<One orienting paragraph for the recipient.>

## How to Answer
<Deadline. Note that partial answers are acceptable — "I don't know" is a valid answer and takes less effort than guessing.>

## <Theme Heading>
<Questions ordered most-important-first, one idea per question (never compound).>

### <Question>
*Why this matters: <1-line context, only if needed to prevent throwaway answers>*
>

## Anything Else?
<Catch-all for any missed context>

</questionnaire-template>