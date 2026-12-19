# 01 · Product brief

## One line 

**Paatra** (working name; पात्र means "eligible") is a WhatsApp number a family can talk to in Hindi. It finds the government benefits the whole household appears eligible for, explains why and which documents to bring, checks those documents from a photo, and follows up until the money arrives.

## The problem Statement

India moves huge sums to citizens directly: **₹7.52 lakh crore through DBT in FY 2025-26 alone, across 319 central DBT schemes** ([dbtbharat.gov.in](https://dbtbharat.gov.in), read 18 Dec 2026). But the system assumes people know what they qualify for.

- **Too many schemes to know about.** myScheme lists **4,700+** central and state schemes ([FAQ](https://www.myscheme.gov.in/faqs)). Eligibility depends on a mix of age, land, income, ration card, occupation, disability and more, often for different people in the same household.
- **The tools assume literacy and patience.** Portals are forms. Middlemen and service centres charge fees and only help with the scheme you already know to ask for.
- **Applications fail on documents.** A name spelled differently on the Aadhaar and the passbook, or an expired income certificate, means a wasted day and often a family that gives up.
- **Nobody checks whether money arrived.** Exclusion is real: for example, 27.5% of MGNREGA workers were not eligible for Aadhaar-based payment in April 2025 ([LibTech via ThePrint](https://theprint.in/india/around-27-of-total-mgnregs-workers-still-ineligible-for-abps-says-report/2633207/)).

## Who it's for

| User | Situation | What they need |
|---|---|---|
| **Primary: low-income families**, rural and peri-urban, in a Hindi-speaking state | One shared smartphone; WhatsApp voice notes every day; reads Hindi slowly or not at all | To find out, in their own words and without forms, what they can claim and how |
| **Helpers**: ASHA and anganwadi workers, SHG leaders, NGO field staff, CSC operators | Each helps many families | A fast, reliable way to screen a family and send them off prepared |
| **Partners**: district administration, NGOs, CSR funders | Fund or run outreach | Proof that families actually received money, at a known cost per family |

### Persona (illustrative)

> **Sunita Devi, 34, Barabanki district, Uttar Pradesh.**
> - **Household:** her husband Ramesh (38) farms a small plot in his own name. Daughter Pooja (15) is in class 10, son Arjun is 9, and mother-in-law Kamla Devi (67) is widowed.
> - **What they own:** one smartphone, Ramesh's, and a priority-household ration card.
> - **What Sunita knows:** she has heard of "pension" and "Kisan Nidhi" but doesn't know who in the family qualifies, where to go, or what to bring.
>
> **What Paatra finds** (every result comes from verified rules; amounts shown only from official sources):
> - PM-KISAN for Ramesh (₹6,000 a year).
> - A widow or old-age pension for Kamla.
> - A scholarship check for Pooja.
> - Low-cost insurance for the adults with bank accounts.
> - **Upcoming:** Kamla turns 70 in three years and becomes eligible for Ayushman cover for seniors.
> - **Document check:** Kamla's Aadhaar says "Kamla Devi" but her passbook says "Kamala Devi". Get it corrected before applying.

## How it works for the family

1. **Say hello.** One voice note in Hindi. Paatra explains what it does and asks for consent: send 1 to agree, or DELETE any time.
2. **Answer a few questions** by voice, typing or tapping buttons. There are about 10, and each one is asked only if it changes an outcome.
3. **Get the list.** A short voice note plus a text list:
   - what the family appears eligible for, and for whom;
   - why;
   - what to bring;
   - where to apply.
   There's also a shareable Family Benefits Card.
4. **Check documents.** Send a photo. Paatra says what to fix. The photo is never stored.
5. **Hear back.** At 2, 4 and 8 weeks Paatra asks: *Applied · Money received · Stuck*. "Stuck" gets a specific next step.

## What it is, and what it is not

| It is | It is not |
|---|---|
| An eligibility finder for one family at a time, using rules copied from official sources and checked by two people | A general chatbot (it declines off-topic questions; Meta's terms also require this) |
| A document *pre-check* that catches common mismatches | A document *verifier* (it can't tell if a document is genuine) |
| A guide to where and how to apply | An application-filing service (v1 hands over to the CSC, the portal, or official bots such as Ayushman Sarathi) |
| Free for families, always | A data business: no data is sold and partners only see totals |

## Scope of version 1

- Hindi; one state (Uttar Pradesh by default); about 15 schemes, central and state.
- WhatsApp: voice, text, buttons and photos.
- Consent, `DELETE`, and a 60-day retention limit.
- Follow-ups at 2, 4 and 8 weeks.
- **Later:** more languages, helper mode, partner dashboard, an IVR channel for basic phones.

## Success metrics

**North star: families who report receiving money from at least one scheme Paatra identified.**

| Metric | Hackathon target | Pilot target (12 weeks, 1 district, ~1,000 families). These are hypotheses to test |
|---|---|---|
| Golden test families with correct results | 20 / 20 | 20 / 20 on every release |
| Questions per family (median) | ≤ 12 | ≤ 10 |
| Reply time on a question turn | p50 ≤ 6 s | p50 ≤ 6 s, p90 ≤ 12 s |
| Families who consent and reach results | — | ≥ 60% |
| Schemes found per family (median) | — | ≥ 2 |
| Follow-up response rate | — | ≥ 40% |
| Families with ≥ 1 application started by week 4 | — | ≥ 50% of families with an eligible result |
| Families reporting money received by week 8 | — | ≥ 25% (to be calibrated) |
| Reports of "office said not eligible" | — | < 2% of families |
| Cost per family served | ₹46 (Twilio, test build) | ≤ ₹30 |

## Business model

- **Families never pay.**
- **CSR and philanthropic funders** pay per family served, and later per verified outcome (money received). At ₹26 per family, ₹10 lakh serves about 38,000 families before operating costs.
- **Districts and states** license the eligibility engine and dashboard, and can adopt the open, cited rules.
- **NGOs and field networks** get helper mode to multiply their staff (partners, not rivals; see [06-competitive-analysis.md](06-competitive-analysis.md)).

## Principles

1. **Trust over cleverness.** Python decides, every rule cites its source, and we say "you appear eligible; the department decides".
2. **Ask only what matters.** Every question must change an outcome.
3. **Collect the minimum, delete on request.** No photos, Aadhaar last 4 digits only, 60 days.
4. **Never leave a family on "seen".** Degrade to text or buttons rather than go silent.
5. **Measure what reached the family.** Money received, not messages sent.

## Open questions

1. Which district and which partner for the pilot? This decides the state too.
2. Do we record question audio with a human voice (warmer, more trusted) or generate it with text-to-speech (easier to update)? Test both with 10 users.
3. How do we handle shared phones: one family per number, or helper mode from day 1?
4. What's the legal basis and retention period for pseudonymous outcome analytics (13 months is proposed in [M12](modules/M12-partner-dashboard.md))?
