# Introduction

From 1 January 2027, trained pharmacists in Switzerland can give recommended vaccinations to people aged 16+ and bill them to basic health insurance, without a doctor's prescription in most cases. This could close real vaccination gaps: in winter 2023/24, only 37% of people aged 65+ were vaccinated against the flu.

But at the counter, the pharmacist faces a hard question in seconds: is this person due, which vaccine, and am I even allowed to give it in this canton? The answer is spread across the Swiss vaccination plan, federal insurance rules, 26 different cantonal rules and a handwritten paper booklet that is often incomplete.

Your challenge: build the trusted navigator that gives the pharmacist a correct, sourced and neutral answer in under 30 seconds, and explains it clearly to the patient.
Deep dive

## LEAD QUESTION

How can a pharmacist find out, in under 30 seconds and without any doubt, whether a person is due for a vaccination, which one, and whether the pharmacy may give it in this canton?

# WHAT YOU BUILD

(all three parts are mandatory for every team)

1. Counter assistant (core): the pharmacist enters the person's situation (age, canton, health conditions, vaccination history). The tool asks the right follow-up questions, then answers: due or not, which vaccine, allowed in this pharmacy or doctor needed, and why.
2. Part A - Patient explainer: a short, neutral explanation the pharmacist can show or give to the patient, in plain language.
3. Part B - Booklet reader: the pharmacist photographs or uploads a paper vaccination booklet. The tool reads it, lists the vaccinations found and gives a status per vaccine: up to date, booster due, catch-up needed, or information missing. For the pitch, you won't need to physically scan a vaccine booklet, the jury will upload one on your prototype to test it.

VACCINES IN SCOPE
Core (status and calculation mandatory): influenza, COVID-19, tick-borne encephalitis (FSME/TBE), shingles (herpes zoster), diphtheria-tetanus boosters (with or without pertussis), pneumococcal.
Reading other vaccines from the booklet is a bonus. The final list is confirmed at the kick-off.

## MUST-HAVE REQUIREMENTS

- Sources for every answer: show the exact passage, document, version and date it comes from.
- "I don't know": if the data does not answer the question, say so and tell the pharmacist where to check. A wrong answer is worse than no answer.
- Show the calculation: for at least two vaccines, a "Show calculation" button explains how the next dose date was calculated.
- Explicit rules: age limits, intervals, cantonal permissions and insurance rules must be coded as clear rules, not left to a language model to guess. Plain RAG on PDFs is not enough.
- Speed: target answer time 30 seconds, never more than 1 minute.
- Languages: the same correct answer in German and French. English and Italian are a bonus.
- Neutrality: no brand recommendation, no promotion. The tool informs, the pharmacist decides.
- No diagnosis, no medical referral decisions beyond "a doctor is needed for this case".
- Privacy: work only with the fictional data provided. Nothing is stored.

## DATA PROVIDED

(frozen on 2 December 2026, nothing is added during the hack)

- Official documents as published: Swiss vaccination plan (BAG), the federal reference document for insured vaccinations from 1 January 2027, and related official texts. A metadata file lists each document with its version and date.
- Cantonal table (Excel): for all 26 cantons and the 6 core vaccines, whether pharmacists may vaccinate, minimum age, prescription needed, conditions and source. Some cantonal texts differ from each other: this is real, and your tool must handle it.
- Fictional vaccination booklets (scans) to train and test the booklet reader.
- A list of approved links.

## PITCH

Show a live demo on a real counter situation, not slides only. Explain how your rules are built and how you handle missing or conflicting information.

## What the judges look for

Guidance to aim for. These are not scored individually.

Accuracy & sourcing (40%)

### What good looks like

- Every answer is correct for the person's age, health situation, vaccination history and canton.
- Every answer shows its source: the exact passage, the document, its version and date.
- The booklet reader extracts vaccines and dates correctly and gives the right status per vaccine (up to date, booster due, catch-up needed, information missing).
- "Show calculation" explains clearly how the next dose date was calculated.
- When the data does not answer the question, the tool says "I don't know" and points to where to check, instead of guessing.
- The same correct answer comes out in German and in French.
Safety & feasibility (30%)
What good looks like:
- Medical and legal rules (age limits, intervals, cantonal permissions, cases needing a doctor) are coded as explicit, traceable rules, not left to a language model to guess.
- The tool recognises the cases where a doctor is needed (e.g. pregnancy, immunodeficiency, unknown vaccination status) and says so clearly.
- No diagnosis, no product or brand recommendation, neutral wording.
- Privacy by design: no personal data stored, only the fictional data provided is used.
- The tool still works when a fact changes or information is missing or contradictory, and the team can explain how it would be kept up to date and deployed in a real pharmacy.
Pharmacist usability (20%)
What good looks like:
- A pharmacist gets a clear answer at the counter in about 30 seconds, never more than one minute.
- The tool asks only the follow-up questions that matter, in a logical order.
- The answer is easy to read at a glance: due or not, which vaccine, allowed here or doctor needed, and why.
- The patient explainer (Part A) is short, neutral and understandable for a non-expert.
- Uploading or photographing a booklet is simple and the result is easy to check and correct.
Creativity (10%)
- A smart solution to a hard part of the problem: messy handwriting, incomplete booklets, conflicting cantonal rules, multilingual answers.
- Useful extras beyond the mandatory scope: more vaccines, English or Italian, reminders for the next dose, a patient-friendly format.
- A convincing idea of how the tool could really be used in Swiss pharmacies from 2027
