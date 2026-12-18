# Writing Rules

The one rule set for prose people read: docs, KB pages, release notes, READMEs, UI copy, Jira and Confluence text. It covers English and Polish. Other rules point here instead of repeating it.

## Protect First

These win over every rule below.

- Keep every fact, number, name, date, link and condition, and the strength of each claim. "May" stays "may", "important" does not become "must", a plan stays a plan, "some" does not become "all".
- Leave quotations, code, commands, paths, identifiers, UI labels and defined legal terms exactly as they are.
- Add nothing the source does not say. If a vague sentence hides a detail you do not have, cut the vagueness or ask.
- One sign alone proves nothing. A correct technical term, a real three-item list or a needed contrast stays. Text that already reads well stays unchanged.
- Follow the genre. A contract keeps its formal wording, a chat comment keeps its fragments, a product keeps its form of address (Pan/Pani, Ty or impersonal).

## Rules

| # | Do this | English tells | Polish tells |
|---|---------|---------------|--------------|
| 1 | Say what it is. Keep the negated half only when it corrects something a reader really believes. | "not just X but Y", "it's not X, it's Y" | "nie X, lecz Y", "to nie tylko X, ale też Y" |
| 2 | Open with the point: no scene-setting, no question you answer yourself, no announcement. | "In today's...", "Let's dive into", "Here's the thing", "It's worth noting" | "W dzisiejszych czasach", "Warto zauważyć", "Należy podkreślić", "Zastanawiasz się, jak...?" |
| 3 | Stop after the last fact. No recap, moral or cheer. | "Overall", "In conclusion", "And that's it!", "Happy coding!" | "Podsumowując", "Reasumując", "I to robi różnicę" |
| 4 | State the size of the change, not its importance. | "game-changer", "milestone", "plays a crucial role" | "to zmienia zasady gry", "kamień milowy", "odgrywa kluczową rolę" |
| 5 | Cut the effect glued to the end of a sentence, or give it its own sentence with a real result. | ", ensuring...", ", highlighting...", ", enabling..." | ", zapewniając...", "co pozwala na...", "co ma na celu..." |
| 6 | Replace a stock word with the property it hides. | "robust", "seamless", "comprehensive", "cutting-edge", "holistic", "leverage", "utilize", "streamline", "empower", "delve" | "kluczowy", "kompleksowy", "dedykowany", "innowacyjny", "szeroki wachlarz" |
| 7 | Use "is" and "has". | "serves as", "stands as", "boasts" | "stanowi", "pełni rolę", "posiada" |
| 8 | Let the content set the length of a list. Do not round up to three items. | "fast, simple and reliable" | "szybko, prosto i wygodnie" |
| 9 | Name the source and what it found, or drop the appeal. | "experts agree", "studies show" | "eksperci podkreślają", "badania pokazują", "powszechnie wiadomo" |
| 10 | Do not answer an objection nobody raised. | "some might say", "don't get me wrong" | "ktoś mógłby powiedzieć", "nie zrozum mnie źle" |
| 11 | Hedge once, as much as the evidence needs. | "could potentially" | "może potencjalnie", "wydaje się, że może" |
| 12 | Join clauses with words, a comma, a colon or a full stop. No em dash, spaced en dash or double hyphen. Ranges (20–25) and empty table cells keep theirs. | "fast — and safe" | "szybko – i bezpiecznie", also after a bold label |
| 13 | Vary sentence length and openings. Three sentences in a row of one shape is too many, and so is a run of short ones. | "It checks. It logs. It reports." | "Sprawdza. Loguje. Raportuje." |
| 14 | Use bold for what a reader scans for. Drop a bold label that repeats its item, an emoji in a heading, and a first sentence that repeats the heading. | "**Speed:** Speed is better" | "**Szybkość:** szybsze działanie" |
| 15 | Remove chat residue. A real request to a real person stays. | "Great question!", "I hope this helps", "as of my last update" | "Świetne pytanie!", "Mam nadzieję, że to pomoże", "Oczywiście! Oto..." |
| 16 | Write about the subject, not about the document. | "This section describes..." | "W niniejszym dokumencie przedstawiono..." |
| 17 | In a reply, answer first and skip what the reader told you. | "As you mentioned..." | "Tak jak wspomniano..." |
| 18 | Name who acts when it matters who. Passive is fine when the actor is unknown or irrelevant. | "an error was made" | "została przeprowadzona weryfikacja" |

## Polish Only

- Calques: "robi sens" is "ma sens", "adresować problem" is "rozwiązać", "w oparciu o" is "na podstawie", "na koniec dnia" is "ostatecznie", "wspierać format" is "obsługiwać", "dedykowany dla" is "przeznaczony dla" or "osobny".
- Use the verb inside the noun: "dokonać weryfikacji" is "sprawdzić", "w celu zapewnienia" is "żeby".
- Outside legal text drop officialese: "należy" becomes an instruction or names who does it, "w przypadku gdy" is "jeśli", "niniejszy" is "ten", "celem" is "żeby".
- Headings and labels take one capital ("Zarządzanie rezerwacjami"). Quotation marks are „ ”.

## Check

`scripts/tells.py <file>` in the `brand-voice` skill folder lists the tells a pattern can find. A hit is a question, not an order: keep it when the sentence needs it. Never bend a fact to bring the count down. Rules 8 to 11 and 16 to 18 need a reader as well.

Ideas credited to [humanizer](https://github.com/blader/humanizer) (MIT) and Wikipedia's [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing); the wording and the Polish half are ours.
