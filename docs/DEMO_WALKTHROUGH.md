# Demo tour, about 25 minutes

Everything here is invented. There is no sign-in. In the dashboards, **View as** at the top right shows the screen as a different staff member. Case numbers other than `C26-KLN234` are random, so look for the description.

## 1. Add a case (6 minutes)

Open http://localhost:5173, choose a language and press **Add a new case**.

1. Press **Check and send** straight away. The form says which starred questions still need an answer, and does not go on.
2. Answer "No" to the first question. Under **Your story**, press **Speak** and talk in Urdu or English, or paste this:
   > I took 50,000 rupees advance from the kiln owner. Now they say I owe 200,000. I have worked here for seven years. They do not let us leave. My children also work.
3. The Intake Agent shows what it understood, each fact beside your own sentence. Press **Right, fill it in** and watch the form below fill.
4. Type "abc" as the advance. The box turns red and says what it needs. Correct it.
5. Tick **I do not remember the year**. The Work History Agent asks for two ages and one flood, and works out a range of years.
6. Under **Photos of papers**, add `backend\demo_data\kiln_ledger_en.png`. It is read in a few seconds. Check a line as **Right** or **Not right**. Pages 2 and 3 are missing, one balance does not add up, and the paper says Rs. 80,000 where you said Rs. 50,000.
7. Press **Check and send**, read the summary and send it. Write down the case number and secret code.

**Try it in Urdu:** add another case in Urdu, with a story in Urdu. Then open it in the NGO dashboard: the summary shows the story in English, and every Urdu text has its English under it.

**Try the safety path:** answer "Yes" to the first question. Only three questions keep their star.

**Any paper, without a case:** on the first page, **Turn a paper into text** reads a photo and gives the words back. **Help near me** lists real organisations by district.

## 2. The NGO dashboard (3 minutes)

Open the **NGO dashboard**. The four boxes at the top show what needs a person. Open your new case.

- The line of steps shows where the case is. **What to do now** gives one next step.
- Look through **The story**, **Work history** and **Papers**. Everything the agents prepared is there, including your Right and Not right marks.
- Choose **Verify the case**. Tick the five checks and choose a lawyer in the same window. The case then goes straight to that lawyer. Leave one check open and it stays where it is.

Staff can also fill in a case together with a worker: press **Add a case**.

## 3. The case from the project brief (3 minutes)

Open **C26-KLN234**.

- **The story** opens with a one-page complaint summary you can print or save as a Word file.
- **Facts to check** opens with all seven sources side by side. The first advance is Rs. 50,000 for the worker, 80,000 in the clerk's register, 60,000 for a relative, 50,000 in an interview from 2021 and 80,000 in the ledger. None is chosen, and each difference comes with a question to ask. Press **Add a record or interview** to add another. There is no score for the worker. Try to mark a fact as **Disproved** without a contradicting source. It is refused.
- **Work history.** The start of work is a range, 2015 to 2017, built from six memories.
- **Debt and pay.** The ledger's own balance is Rs. 5,000 more than its entries add up to. The screen shows the gap and draws no conclusion.
- **Papers.** The photo and its text stand side by side. Change a number, press **Save the text and send it again**, and the rows follow.
- **Support.** The plan, and below it shelters, jobs, papers and schools near Hyderabad. Press **Add to the plan** to turn one into a call for somebody to make.
- **Follow-ups.** Three check-ins are already planned.

## 4. The legal dashboard (3 minutes)

Open the **Legal dashboard** and choose **View as: Lawyer (Nadia)**. Open C26-KLN234 to see the case brief. Open **Legal document and drafts** and press **Prepare the full legal document**. Edit it, approve it as the lawyer and download the Word file.

Open the case marked **Ready for human approval** and choose **Submission**. The four steps are: the lawyer proposes, the worker agrees, the coordinator approves, a person confirms the filing.

Now choose **View as: Legal coordinator**. Two cases are past the 7-day target. Open the one marked **Escalation recommended**. The High Court appears as a question for a qualified lawyer, never as an automatic step. Press **Reassign** and pick the other lawyer. The clock restarts.

## 5. The admin dashboard (5 minutes)

Open the **Admin dashboard**.

- **Lawyers who applied.** Open Farah Khaskheli. The licence photo is beside the form, with a hint whether the number was found on it. **Approve** opens only after all five checks and a note about the bar council.
- Open http://localhost:5173/lawyers and apply yourself with invented details. Use **Speak** on any box. Then approve your own application as administrator, and the new lawyer appears under **View as**.
- **NGOs and shelters.** Choose a district on the left. Every entry shows its phone number and the page it was read on. Press an email address, or **Prepare a letter**, and choose **Open in Gmail**. The letter is ready in a new message. Then try **Record a call or visit**. Then add an organisation of your own with its exact place.
- **Jobs and services** works the same way. A job can be added only when you confirm that it has no advance.

## 6. Follow-ups and original files (1 minute)

In the NGO dashboard, **Follow-ups** shows what is late, due today and coming up. **Original files** lists every photo and recording from every case. Press **Check that nothing has changed**.

## 7. The records (1 minute)

In the NGO dashboard, open **More**. **What the agents did** lists every run. **History of changes** shows who did what and checks that no entry has been altered.

In the **Law library**, ask "Does a worker have to repay peshgi?" Then ask "What is the minimum wage in Sindh?" The second has no verified record, so the system says so.
