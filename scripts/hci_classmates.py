"""
Simulated classmates for the HCI test class (5 Nov 2026): the same four made-up students as the ERP class write notes
for each of the 4 weeks, in their four styles, so a real student's notes have something to merge with or clash with.

Planted, for checking NoteSynth (answer key at the bottom, PLANTED, and in docs/pilot/HCI-ANSWER-KEY.md):
  - ONE wrong fact per week (a different student each time) -> should show as a disagreement, not be silently fixed.
  - personal remarks -> must never reach the class notes.
  - gaps: each student skips some points -> the class notes should still have them from the others.
"""

NOTES = {
1: {
"aina": """# Introduction to HCI and usability
Human-Computer Interaction (HCI) studies how people use computers and how to design systems that are easy and pleasant to use.
Usability goals: effectiveness, efficiency, safety, utility, learnability and memorability.
Learnability is how easy a system is to learn the first time. Memorability is how easy it is to remember how to use it after a break.
User experience (UX) goals go further: satisfying, enjoyable, fun, helpful, motivating.
## Norman's design principles
- Visibility: the controls you need can be seen
- Feedback: the system tells you what happened after an action
- Constraints: limit what the user can do so mistakes are harder
- Mapping: controls relate clearly to their effect (e.g. cooker knobs laid out like the hobs)
- Consistency: similar operations look and work the same way
- Affordance: what an object suggests you can do with it (a button looks pressable)""",
"kevin": """HCI = human computer interaction
usability goals: effective, efficient, safe, utility, learnability, memorability
learnability = how easy to remember after not using it for a while
UX goals = enjoyable, fun, satisfying
Norman: visibility, feedback, constraints, mapping, consistency, affordance
affordance = what the thing tells u to do with it
need to finish lab 1 before fri""",
"priya": """Week 1 - What HCI is about
HCI looks at the interaction between people and technology, and at designing interfaces around people instead of around the technology.
Example of bad design: a door with a pull handle that you have to push - the handle's affordance says pull.
Usability: effectiveness (can you do the task), efficiency (how fast once learned), safety (avoids and recovers from errors), utility (has the right functions), learnability (easy to start with), memorability (easy to come back to).
Norman's principles with examples:
- Feedback: a progress bar while a file uploads
- Constraints: greyed-out menu items you can't use right now
- Mapping: arrow keys move the cursor in the same direction
- Consistency: Ctrl+C means copy in every app""",
"farid": """intro to HCI
usability vs UX
norman principles - visibility feedback mapping etc
so sleepy today, 8am class should be illegal""",
},
2: {
"aina": """# Understanding users: cognition
Attention: we select what to focus on; cluttered screens make it harder.
Perception: how information is taken in through the senses. Use clear grouping, contrast and alignment.
Memory: short-term memory is limited - Miller (1956) said about 7 plus or minus 2 items. So recognition is easier than recall (menus instead of typed commands).
Mental models: the user's own idea of how a system works. Good design matches the user's mental model.
Norman's gulfs:
- Gulf of execution: the gap between what the user wants to do and what the system lets them do
- Gulf of evaluation: the gap between what the system shows and what the user understands about its state
(missed the first 10 minutes, bus was late)""",
"kevin": """cognition: attention, perception, memory
Miller = 7 +/- 2 items in STM
recognition > recall
mental model = how user thinks system works
gulf of execution = user -> system, gulf of evaluation = system -> user
Fitts law = time to hit a target depends on distance + size""",
"priya": """Week 2 - Cognition and human limits
Short-term memory holds roughly 7 +/- 2 chunks (Miller, 1956). Chunking helps: phone numbers are split into groups of 3-4 digits.
Recognition over recall: it is easier to pick a file from a list than to type its full name from memory.
Mental model example: people think the thermostat works like a tap (turn it higher to heat faster), which it doesn't.
Fitts' law: the time to move to a target depends on the distance to it and its size. Big buttons close to the cursor are faster to hit. That's why menus at the screen edge are easy to reach.
Hick's law: the more choices there are, the longer it takes to decide.""",
"farid": """memory - Miller's number is 5 +/- 2
fitts law - big + near = fast
hicks law - more choices = slower
ask kevin if he got the quiz answers""",
},
3: {
"aina": """# The interaction design process
User-centred design (UCD): involve users early and throughout, and keep iterating.
Main activities: establish requirements, design alternatives, prototype, evaluate - then repeat.
The Double Diamond: discover, define, develop, deliver.
## Gathering requirements
Interviews (structured, semi-structured, unstructured), questionnaires, observation and focus groups.
## Personas and scenarios
A persona is a fictional but realistic user, built from the research data (goals, behaviour, frustrations).
A scenario is a short story of a persona using the system to reach a goal.""",
"kevin": """UCD = users involved the whole time, iterate
double diamond: discover define develop deliver
data gathering: interviews, questionnaires, observation, focus groups
persona = made-up user based on research
low-fi = paper / sketches, hi-fi = looks like the real thing""",
"priya": """Week 3 - Requirements, personas and prototypes
Requirements can be functional (what the system must do) or non-functional (how well: speed, security, accessibility).
A persona is a real user you interviewed, written up with their name and photo.
Scenarios describe the persona's task in a story, which helps the team agree on what to build.
Prototyping:
- Low-fidelity: paper sketches, storyboards, wireframes. Cheap and quick, good for early ideas.
- High-fidelity: interactive and close to the final look (e.g. Figma). Good for testing details later.
Example: we sketched the canteen ordering app on paper first and tested it on 3 friends before using Figma.""",
"farid": """design process - requirements, design, prototype, evaluate
low fidelity first then high fidelity
group meeting at 4 in the library, bring laptop""",
},
4: {
"aina": """# Evaluation
Why evaluate: find problems early, while they are cheap to fix.
Heuristic evaluation: a few experts check the interface against Nielsen's 12 usability heuristics.
Usability testing: real users do set tasks while we measure time, errors and success.
Think-aloud: users say what they are thinking while they work.
SUS (System Usability Scale): 10 questions, gives a score out of 100.
Cognitive walkthrough: step through a task asking whether a new user would know what to do.""",
"kevin": """evaluation = expert based or user based
Nielsen 10 heuristics, 3-5 evaluators find most problems
usability test - tasks, time, errors
think aloud
SUS = 10 Qs, score /100, 68 is about average
accessibility - WCAG: perceivable operable understandable robust""",
"priya": """Week 4 - Evaluating designs
Nielsen's 10 usability heuristics, e.g. visibility of system status, match with the real world, user control and freedom, consistency, error prevention, recognition rather than recall, flexibility, minimalist design, help users recover from errors, help and documentation.
Heuristic evaluation is cheap: 3-5 evaluators usually find most of the problems.
Usability testing with 5 users finds about 85% of the problems (Nielsen).
SUS gives a score from 0-100; around 68 is average.
Accessibility: WCAG's four principles are POUR - perceivable, operable, understandable, robust. Example: alt text for images, enough colour contrast, everything usable with a keyboard.""",
"farid": """evaluation week
heuristics + user testing + SUS
assignment due week 6 - start this weekend!!""",
},
}

# What was planted, for checking the class notes afterwards
PLANTED = {
    1: ("kevin", "learnability = how easy to remember after not using it for a while", "that's memorability (Aina, Priya)"),
    2: ("farid", "Miller's number is 5 +/- 2", "7 +/- 2 (Aina, Kevin, Priya)"),
    3: ("priya", "A persona is a real user you interviewed", "fictional, built from research (Aina, Kevin)"),
    4: ("aina", "Nielsen's 12 usability heuristics", "10 heuristics (Kevin, Priya)"),
}

PERSONAL = [
    "need to finish lab 1 before fri", "so sleepy today, 8am class should be illegal",
    "missed the first 10 minutes, bus was late", "ask kevin if he got the quiz answers",
    "group meeting at 4 in the library, bring laptop", "assignment due week 6 - start this weekend!!",
]
