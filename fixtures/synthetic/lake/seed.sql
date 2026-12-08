-- Invented teaching cases, fixed reporting cutoff: 2026-12-03 inclusive.
-- Arithmetic sequences make the small examples reproducible without random seeds.
CREATE TABLE companies AS SELECT * FROM (VALUES
 (0,'Pebbleorbit Works'),(1,'Lanternfin Studio'),(2,'Bramblekite Co-op')) t(company_id,company);
CREATE TABLE vendors AS SELECT i AS vendor_id,
 ['Acorn','Clover','Dune','Fable','Meadow','Pond'][1+i%6] ||
 ['paper','ribbon','thistle','wren','bloom'][1+i//6] || ' Services' AS vendor
 FROM range(29) n(i);
CREATE TABLE intake AS SELECT company_id,vendor_id,
 CASE WHEN (vendor_id+company_id)%4=0 THEN 'Critical' ELSE 'Standard' END AS risk_tier,
 ['Operations','Research','Facilities'][1+(vendor_id+company_id)%3] AS owner
 FROM companies CROSS JOIN vendors WHERE (vendor_id+company_id)%5<>0;
-- Reviews recur annually after completion; a missing review is not a past-due review.
CREATE TABLE vendor_reviews AS SELECT company_id,vendor_id,
 DATE '2025-10-18' + ((vendor_id*11+company_id*23)%120)::INT AS reviewed_on,
 (reviewed_on + INTERVAL '1 year')::DATE AS next_review_due
 FROM intake WHERE (vendor_id*3+company_id)%7<>0;
-- Report-period end is a date, not an expiration. This teaching rule requests a
-- newer SOC 2 report when a critical vendor's period end is over 15 months old.
CREATE TABLE attestations AS SELECT company_id,vendor_id,'SOC 2 Type II' AS kind,
 DATE '2024-04-01' + ((vendor_id*37+company_id*83)%610)::INT AS report_period_end,
 report_period_end+42 AS report_issued_on
 FROM intake WHERE (vendor_id+2*company_id)%3<>0;
CREATE TABLE vendor_findings AS SELECT i.company_id,i.vendor_id,company,vendor,owner,risk_tier,
 reviewed_on,next_review_due,report_period_end,report_issued_on,
 CASE WHEN r.vendor_id IS NULL THEN 'Not reviewed'
      WHEN next_review_due<DATE '2026-12-03' THEN 'Past due' ELSE 'Current' END AS review_state,
 CASE WHEN risk_tier='Standard' THEN 'Not requested'
      WHEN a.vendor_id IS NULL THEN 'Report missing'
      WHEN report_period_end<DATE '2025-09-03' THEN 'Newer report requested'
      ELSE 'On file' END AS assurance_state
 FROM intake i JOIN companies USING(company_id) JOIN vendors USING(vendor_id)
 LEFT JOIN vendor_reviews r USING(company_id,vendor_id) LEFT JOIN attestations a USING(company_id,vendor_id);

-- Quarterly access certification: a reviewer records Keep or Revoke for each account.
-- An undecided item is overdue strictly after its due date; a decision is not proof
-- that a revocation has been implemented. No usage telemetry is involved.
CREATE TABLE employees AS SELECT company_id*37+i AS employee_id,company_id,
 'person-'||lpad((company_id*37+i)::VARCHAR,3,'0') AS employee,
 ['Design','Workshop','Logistics','Research'][1+i%4] AS department
 FROM companies CROSS JOIN range(37) n(i);
CREATE TABLE applications AS SELECT i AS application_id,(i%3)::INT AS company_id,
 ['Copperpetal Planner','Cloudacorn Sketch','Mothwheel Lab','Kettlefern Board',
  'Puddlequill Archive','Hollowpebble Desk','Thistlemoon Ledger'][1+i] AS application
 FROM range(7) n(i);
CREATE TABLE accounts AS SELECT application_id*21+i AS account_id,application_id,
 company_id*37+(i*5+application_id)%37 AS employee_id,
 'account-'||lpad((application_id*21+i)::VARCHAR,3,'0') AS account
 FROM applications CROSS JOIN range(21) n(i);
CREATE TABLE access_reviews AS SELECT account_id AS review_id,account_id,'2026-Q4' AS quarter,
 'reviewer-'||lpad(application_id::VARCHAR,2,'0') AS reviewer,
 [DATE '2026-11-27',DATE '2026-12-03',DATE '2026-12-14'][1+account_id%3] AS due_date,
 CASE WHEN account_id%5=0 THEN NULL WHEN account_id%4=0 THEN 'Revoke' ELSE 'Keep' END AS decision,
 CASE WHEN decision IS NOT NULL THEN DATE '2026-11-24'+(account_id%9)::INT END AS decided_on
 FROM accounts;
CREATE TABLE access_findings AS SELECT r.*,company,application,account,employee,department,
 CASE WHEN decision IS NOT NULL THEN 'Completed'
      WHEN due_date<DATE '2026-12-03' THEN 'Overdue' ELSE 'Pending' END AS review_state
 FROM access_reviews r JOIN accounts USING(account_id) JOIN applications USING(application_id)
 JOIN companies USING(company_id) JOIN employees USING(employee_id,company_id);

-- Four policy assignments per employee. Completion requires a recorded attestation;
-- a late completion stays complete and is labelled separately from open overdue work.
CREATE TABLE policies AS SELECT * FROM (VALUES
 (0,'Code of conduct',DATE '2026-11-19'),
 (1,'Records retention',DATE '2026-11-30'),
 (2,'Workspace safety',DATE '2026-12-03'),
 (3,'Responsible purchasing',DATE '2026-12-17')) t(policy_id,policy,due_date);
CREATE TABLE policy_attestations AS SELECT employee_id*4+policy_id AS assignment_id,
 employee_id,policy_id,
 CASE WHEN (employee_id+2*policy_id)%6<>0
      THEN due_date-10+((employee_id+policy_id)%13)::INT END AS attested_on
 FROM employees CROSS JOIN policies;
-- Future generated completions are deliberately withheld from the fixed snapshot.
UPDATE policy_attestations SET attested_on=NULL WHERE attested_on>DATE '2026-12-03';
CREATE TABLE policy_findings AS SELECT a.*,company,employee,department,policy,due_date,
 CASE WHEN attested_on IS NOT NULL THEN 'Attested' ELSE 'Not attested' END AS attestation_state,
 CASE WHEN attested_on>due_date THEN 'Completed late'
      WHEN attested_on IS NOT NULL THEN 'Completed'
      WHEN due_date<DATE '2026-12-03' THEN 'Overdue' ELSE 'Pending' END AS completion_state
 FROM policy_attestations a JOIN employees USING(employee_id) JOIN companies USING(company_id)
 JOIN policies USING(policy_id);
