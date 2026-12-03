export const roles = [
  ['claim', 'Claim'],
  ['evidence', 'Evidence'],
  ['warrant', 'Reasoning'],
  ['objection', 'Objection'],
  ['reply', 'Reply'],
];

export function measures(source) {
  const [before, after] = source.cohorts;
  const minutes = (clock) => {
    const [hours, mins] = clock.split(':').map(Number);
    return 60 * hours + mins;
  };
  const duration = (d) => Math.round(60 * d.medianSchooldayHours);
  return {
    startDifference: minutes(after.schoolStart) - minutes(before.schoolStart),
    sleepBefore: duration(before),
    sleepAfter: duration(after),
    sleepDifference: Math.round(60 * (after.medianSchooldayHours - before.medianSchooldayHours)),
    gradePoints: after.medianGradePercent - before.medianGradePercent,
    changes: source.tardies.map((row) =>
      Number((row.earlierPerStudent - row.laterPerStudent).toFixed(1)),
    ),
  };
}

export function durationLabel(minutes) {
  return Math.floor(minutes / 60) + ' h ' + String(minutes % 60).padStart(2, '0') + ' min';
}

// More than one paragraph can meet the brief. A reply must answer the objection
// actually selected, and the attendance case checks the evidence against the chosen claim.
export function assignments(source) {
  const m = measures(source);
  const [a, b] = source.tardies;
  return {
    sleep: {
      id: 'sleep',
      title: 'Later starts and sleep',
      brief:
        'Write for a student newspaper. What do the two cohorts tell readers about sleep on school days?',
      initial: {
        claim: 'everyone',
        evidence: 'clock',
        warrant: 'difference',
        objection: 'cohorts',
        reply: 'device',
      },
      choices: {
        claim: [
          [
            'bounded',
            'The students sampled in the later-start year typically slept longer on school days.',
          ],
          ['everyone', 'Every Seattle student gained an hour of sleep because school started later.'],
          [
            'association',
            'These two schools offer evidence that a later start can go together with longer school-day sleep.',
          ],
        ],
        evidence: [
          ['clock', 'The morning bell moved from 07:50 to 08:45.'],
          [
            'medians',
            'The median school-day sleep duration rose from ' +
              durationLabel(m.sleepBefore) +
              ' in 2016 to ' +
              durationLabel(m.sleepAfter) +
              ' in 2017.',
          ],
          ['grades', 'The median science grade rose by ' + m.gradePoints + ' percentage points.'],
        ],
        warrant: [
          ['bell', 'The minutes added before the bell must all have become extra sleep.'],
          [
            'difference',
            'The ' +
              m.sleepDifference +
              '-minute difference compares the middle of each sleep distribution, so it supports a claim about the typical participant.',
          ],
          ['individual', 'Subtracting the medians tells us how much longer each student slept.'],
        ],
        objection: [
          [
            'cohorts',
            'The two spring cohorts contained different students, so the year-to-year comparison could reflect other differences.',
          ],
          [
            'measurement',
            'A wrist monitor uses movement to estimate sleep and can mistake quiet wakefulness for sleep.',
          ],
          ['straw', 'Critics of later starts simply want students to be tired.'],
        ],
        reply: [
          [
            'design',
            'Comparing the same course and season at both schools makes the groups more comparable, though other differences could still matter.',
          ],
          [
            'device',
            'Using the same recording method in both years makes the measurements comparable while leaving room for measurement error.',
          ],
          ['dismiss', 'A sample this large removes every possible alternative explanation.'],
        ],
      },
    },
    attendance: {
      id: 'attendance',
      title: 'First-period tardies',
      brief:
        'An editor wants to report how attendance changed. Choose a claim about Franklin alone or compare both schools, then support its exact scope.',
      initial: {
        claim: 'both',
        evidence: 'one',
        warrant: 'scope',
        objection: 'enrolment',
        reply: 'design',
      },
      choices: {
        claim: [
          [
            'both',
            'First-period tardies per student fell further at Franklin than at Roosevelt in the later-start year.',
          ],
          ['universal', 'Later starts prevent lateness for students at every high school.'],
          ['one', 'Franklin recorded fewer first-period tardies per student in the later-start year.'],
        ],
        evidence: [
          [
            'one',
            'Franklin’s rate fell from ' +
              a.earlierPerStudent +
              ' to ' +
              a.laterPerStudent +
              ' first-period tardies per student.',
          ],
          [
            'sleep',
            'Median school-day sleep duration was ' +
              m.sleepDifference +
              ' minutes higher in the later sleep cohort.',
          ],
          [
            'both',
            'Franklin’s rate fell from ' +
              a.earlierPerStudent +
              ' to ' +
              a.laterPerStudent +
              ' tardies per student, and Roosevelt’s from ' +
              b.earlierPerStudent +
              ' to ' +
              b.laterPerStudent +
              '.',
          ],
        ],
        warrant: [
          ['individual', 'The school average tells us that every student personally arrived earlier.'],
          [
            'scope',
            'The larger change in the two schoolwide rates identifies where the decline was more pronounced.',
          ],
          [
            'rate',
            'The rate counts repeated late arrivals per enrolled student, so it describes lateness across the school.',
          ],
        ],
        objection: [
          [
            'time',
            'Other changes between the two school years might also have affected first-period attendance.',
          ],
          [
            'enrolment',
            'A school could record fewer late arrivals simply because fewer students enrolled.',
          ],
          ['straw', 'Anyone questioning these numbers thinks punctuality is unimportant.'],
        ],
        reply: [
          [
            'design',
            'A comparison across two years can describe the observed decline while leaving its cause open.',
          ],
          [
            'rate',
            'Dividing by enrollment addresses the size of the school, although the composition of its student body can still change.',
          ],
          [
            'dismiss',
            'Thousands of late arrivals guarantee that enrollment and other changes are irrelevant.',
          ],
        ],
      },
    },
  };
}

export function review(assignment, draft) {
  const caseId = assignment.id;
  for (const [role] of roles) {
    if (!assignment.choices[role].some(([id]) => id === draft[role]))
      throw Error('Unknown sentence for ' + role);
  }
  const issue = (role, reason) => ({ role, reason });
  const out = [];
  if (caseId === 'sleep') {
    if (!['bounded', 'association'].includes(draft.claim))
      out.push(
        issue(
          'claim',
          'The study compared two samples. “Every student,” “an hour” and “because” each go beyond the result.',
        ),
      );
    if (draft.evidence !== 'medians')
      out.push(
        issue(
          'evidence',
          draft.evidence === 'clock'
            ? 'The bell time establishes the schedule change. Use sleep measurements to support a claim about sleep.'
            : 'Grades measure a different outcome. Which numbers directly measure school-day sleep?',
        ),
      );
    if (draft.warrant !== 'difference')
      out.push(
        issue(
          'warrant',
          draft.warrant === 'bell'
            ? 'A 55-minute timetable change and a 34-minute sleep difference measure different things.'
            : 'The cohorts contain different people. The difference between medians cannot describe each person’s change.',
        ),
      );
  } else if (caseId === 'attendance') {
    if (!['both', 'one'].includes(draft.claim))
      out.push(
        issue(
          'claim',
          'These records cover two schools in two years. Bound the claim to the people and period observed.',
        ),
      );
    if (draft.evidence === 'sleep')
      out.push(
        issue(
          'evidence',
          'Sleep-monitor data describe the study participants. A claim about schoolwide lateness needs attendance records.',
        ),
      );
    else if (draft.claim === 'both' && draft.evidence !== 'both')
      out.push(
        issue(
          'evidence',
          'A comparison of two schools needs both rates. Include Roosevelt or narrow the claim to Franklin.',
        ),
      );
    if (draft.warrant === 'individual')
      out.push(
        issue('warrant', 'A schoolwide rate can fall while some students arrive late more often.'),
      );
    else if (draft.warrant === 'scope' && (draft.evidence !== 'both' || draft.claim !== 'both'))
      out.push(
        issue(
          'warrant',
          'This reasoning compares two declines. Match it to a two-school claim and two-school evidence, or explain the rate for Franklin alone.',
        ),
      );
    else if (draft.claim === 'both' && draft.warrant === 'rate')
      out.push(
        issue(
          'warrant',
          'Defining a rate helps, but the claim compares the two changes. Explain why one decline is larger.',
        ),
      );
  } else throw Error('Unknown essay assignment');
  if (draft.objection === 'straw')
    out.push(
      issue(
        'objection',
        'This assigns critics a motive. Choose a specific challenge to the measurement or comparison.',
      ),
    );
  const replies = {
    sleep: { cohorts: 'design', measurement: 'device' },
    attendance: { enrolment: 'rate', time: 'design' },
  };
  if (draft.reply === 'dismiss')
    out.push(
      issue(
        'reply',
        'Sample size cannot remove a design limitation. Answer the particular objection with a fact about the study.',
      ),
    );
  else if (draft.objection !== 'straw' && replies[caseId][draft.objection] !== draft.reply)
    out.push(
      issue(
        'reply',
        'This answers a different objection. Connect the reply to the concern in the sentence immediately before it.',
      ),
    );
  return out;
}
