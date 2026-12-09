---
description: Walk through every open question or decision one at a time, in Simplified Technical English, with pros and cons per option
argument-hint: [optional: topic to limit the questions to]
---

Walk the user through each open question and decision, one at a time.

## Collect

1. List every question you still need answered and every decision you need the user to make. Include items from earlier in this session. Limit the list to `$ARGUMENTS` when it is not empty.
2. Drop an item when the code or the request already answers it. Keep every decision the user asked to make, unless a later answer makes it moot (see step 6 of "Present each item"). Use a default only for a choice the user delegated, and state it in the final list.
3. Order the items so that an answer that changes later items comes first.
4. Tell the user how many items remain. Do not show the whole list.

## Present each item

Handle one item per turn. Never batch items.

1. State the question in one or two sentences.
2. Give the context the user needs to answer. Define each technical term the first time you use it.
3. Offer 2 to 4 options. For each option, write one line of pros and one line of cons.
4. Mark your recommended option and say why in one sentence. Recommend the clean, testable, sound option, even when it costs more work. Offer a cheaper option only as a labeled trade-off.
5. Ask the user to pick one option. Use `AskUserQuestion` with one question. Put the recommended option first and label it `(Recommended)`. Put the pros and cons in each option description.
6. Wait for the answer. Drop each queued item that the answer makes moot, and mark it not applicable. Then go to the next item.

## Writing rules (Simplified Technical English)

- Write sentences of 20 words or fewer. One idea per sentence.
- Use active voice and present tense. Say "The service rejects the request", not "The request is rejected".
- Use simple, common words. Keep articles ("the", "a"). Use the same word for the same thing every time.
- Give each option a short, plain name. No code names, no abbreviations the user has not seen.
- Put each pro and each con in its own short line. No long paragraphs.
- Do not use filler, praise, or hedges. Do not repeat the question back.

## After the last item

1. List each decision in one line: the item, the choice, and the reason in a few words. List each dropped item as not applicable. For an item that an answer made moot, name that answer.
2. Stop. Do not change files or start work in this command. The user tells the session when to continue.
