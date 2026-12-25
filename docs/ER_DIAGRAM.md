# Database diagram

53 tables, generated from `backend/app/models.py` by `backend/tools/make_er_diagram.py`.
`encrypted` columns are encrypted by the application before they reach PostgreSQL. Shared tables such as `cases` appear in several diagrams.
LangGraph adds its own `checkpoint*` tables, which hold only ids and step names.

## People, access and consent

![People, access and consent](images/database-1.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  roles ||--o{ users : role_id
  organisations |o--o{ users : organisation_id
  roles ||--o{ role_permissions : role_id
  permissions ||--o{ role_permissions : permission_id
  workers ||--o{ consent_records : worker_id
  users |o--o{ consent_records : recorded_by_id
  users |o--o{ system_settings : updated_by_id
  organisations {
    uuid id PK
    text name UK
    text kind
  }
  users {
    uuid id PK
    text email UK
    text full_name
    text password_hash
    uuid role_id FK
    uuid organisation_id FK
    bool is_active
    int failed_logins
    timestamp locked_until
    timestamp last_login_at
    int token_version
  }
  roles {
    uuid id PK
    enum code UK
    text name
    text description
  }
  permissions {
    uuid id PK
    text code UK
    text description
  }
  role_permissions {
    uuid role_id PK
    uuid permission_id PK
  }
  workers {
    uuid id PK
    text ledger_id UK
    bool is_pseudonymous
    text alias
    encrypted full_name
    encrypted phone
    encrypted cnic
    encrypted exact_location
    text safe_contact
    int approx_age
    enum preferred_language
    enum identity_status
    text identity_note
  }
  consent_records {
    uuid id PK
    uuid worker_id FK
    uuid case_id FK
    enum scope
    bool granted
    text purpose
    text method
    enum language
    uuid recorded_by_id FK
    timestamp recorded_at
    timestamp withdrawn_at
  }
  system_settings {
    text key PK
    json value
    text description
    uuid updated_by_id FK
  }
  translations {
    uuid id PK
    text digest UK
    text language
    encrypted english
    bool numbers_match
  }
```

</details>

## Cases and intake

![Cases and intake](images/database-2.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  workers ||--o{ cases : worker_id
  cases ||--o| complaints : case_id
  cases |o--o{ intake_sessions : case_id
  intake_sessions ||--o{ intake_answers : session_id
  cases ||--o{ case_status_history : case_id
  cases ||--o{ case_notes : case_id
  cases ||--o{ human_reviews : case_id
  cases ||--o{ priority_assessments : case_id
  workers {
    uuid id PK
    text ledger_id UK
    bool is_pseudonymous
    text alias
    encrypted full_name
    encrypted phone
    encrypted cnic
    encrypted exact_location
    text safe_contact
    int approx_age
    enum preferred_language
    enum identity_status
    text identity_note
  }
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  complaints {
    uuid id PK
    uuid case_id FK
    enum language
    text channel
    encrypted original_statement
    encrypted translation_en
    text translation_status
    encrypted ai_summary
    encrypted ai_summary_en
    text summary_method
    encrypted worker_correction_note
    timestamp worker_confirmed_at
    json structured
    json missing_information
  }
  intake_sessions {
    uuid id PK
    text token_hash UK
    enum language
    text status
    bool danger_flag
    text channel
    uuid case_id FK
    timestamp expires_at
  }
  intake_answers {
    uuid id PK
    uuid session_id FK
    text question_key
    text question_shown
    encrypted original_answer
    text choice
    json normalised
    text input_method
    bool is_correction
    bool superseded
    timestamp answered_at
  }
  case_status_history {
    uuid id PK
    uuid case_id FK
    text from_status
    text to_status
    text actor_label
    text note
    timestamp at
  }
  case_notes {
    uuid id PK
    uuid case_id FK
    uuid author_id FK
    text visibility
    encrypted body
  }
  human_reviews {
    uuid id PK
    uuid case_id FK
    enum review_type
    enum status
    text title
    text reason
    text requested_by
    json context
    uuid workflow_run_id FK
    uuid decided_by_id FK
    timestamp decided_at
    text comment
  }
  priority_assessments {
    uuid id PK
    uuid case_id FK
    decimal score
    enum level
    bool urgent_human_review
    json factors
    json weights
    text explanation
    uuid overridden_by_id FK
    text override_reason
  }
```

</details>

## Claims, evidence and work history

![Claims, evidence and work history](images/database-3.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  cases ||--o{ claims : case_id
  claims ||--o{ claim_sources : claim_id
  evidence_documents |o--o{ claim_sources : evidence_id
  witness_statements |o--o{ claim_sources : witness_id
  claims ||--o{ claim_verification_assessments : claim_id
  cases ||--o{ evidence_conflicts : case_id
  cases |o--o{ evidence_documents : case_id
  evidence_documents ||--o{ ocr_extractions : evidence_id
  cases ||--o{ witness_statements : case_id
  cases ||--o| employment_histories : case_id
  cases ||--o{ employment_timeline_events : case_id
  employment_histories |o--o{ employment_timeline_events : history_id
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  claims {
    uuid id PK
    uuid case_id FK
    enum category
    encrypted original_wording
    enum original_language
    text normalised_text
    decimal value_amount
    text value_unit
    date date_earliest
    date date_latest
    enum reported_by
    timestamp reported_at
    enum status
    enum proposed_status
    text rationale
    json unknowns
    json next_steps
    uuid reviewed_by_id FK
    timestamp reviewed_at
    text reviewer_comment
    text generated_key
  }
  claim_sources {
    uuid id PK
    uuid claim_id FK
    enum source_type
    enum relation
    bool is_independent
    bool human_confirmed
    text description
    decimal value_amount
    text value_text
    uuid evidence_id FK
    uuid witness_id FK
    enum added_by_kind
  }
  claim_verification_assessments {
    uuid id PK
    uuid claim_id FK
    timestamp at
    enum actor_kind
    uuid actor_id FK
    text actor_label
    text previous_status
    text new_status
    bool is_proposal
    json methods
    text rationale
  }
  evidence_conflicts {
    uuid id PK
    uuid case_id FK
    enum topic
    text title
    json accounts
    text summary
    json possible_explanations
    json questions
    json safe_steps
    enum status
    text resolution_note
    uuid resolved_by_id FK
    timestamp resolved_at
  }
  evidence_documents {
    uuid id PK
    uuid case_id FK
    uuid intake_session_id FK
    enum kind
    encrypted original_filename
    text storage_key UK
    text mime_type
    int size_bytes
    text sha256
    enum uploaded_by_kind
    uuid uploaded_by_id FK
    text language_hint
    bool is_handwritten
    int page_number
    int total_pages
    enum status
    json issues
    bool approved_for_legal
    uuid approved_by_id FK
    encrypted transcript
    text transcript_method
  }
  ocr_extractions {
    uuid id PK
    uuid evidence_id FK
    text engine
    bool is_mock
    text languages
    encrypted raw_text
    encrypted corrected_text
    decimal mean_confidence
    json parsed
    enum review_state
    uuid reviewed_by_id FK
    timestamp reviewed_at
  }
  witness_statements {
    uuid id PK
    uuid case_id FK
    text witness_alias
    text relationship_to_worker
    bool is_independent
    bool consent_given
    bool safety_assessed
    encrypted statement
    enum topic
    enum relation
    decimal value_amount
    int value_year
    uuid recorded_by_id FK
  }
  employment_histories {
    uuid id PK
    uuid case_id FK
    text work_type
    date start_earliest
    date start_latest
    enum start_precision
    text uncertainty
    json clues
    json suggested_questions
  }
  employment_timeline_events {
    uuid id PK
    uuid case_id FK
    uuid history_id FK
    text event_type
    text description
    date date_earliest
    date date_latest
    enum date_precision
    enum source_type
    text source_detail
    text uncertainty
    enum verification_status
    uuid reviewer_id FK
    text reviewer_notes
    bool generated_by_agent
  }
```

</details>

## Debt and wages

![Debt and wages](images/database-4.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  cases ||--o| debt_records : case_id
  cases ||--o{ debt_transactions : case_id
  debt_records ||--o{ debt_transactions : debt_record_id
  evidence_documents |o--o{ debt_transactions : evidence_id
  cases ||--o{ wage_records : case_id
  cases ||--o{ financial_analyses : case_id
  cases |o--o{ evidence_documents : case_id
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  debt_records {
    uuid id PK
    uuid case_id FK
    decimal worker_reported_advance
    decimal worker_reported_balance
    text currency
  }
  debt_transactions {
    uuid id PK
    uuid case_id FK
    uuid debt_record_id FK
    uuid evidence_id FK
    int line_no
    date txn_date
    text date_text
    enum kind
    decimal amount
    encrypted description
    enum source
    enum review_state
    json original_values
    text worker_says
    bool needs_check
    uuid reviewed_by_id FK
  }
  wage_records {
    uuid id PK
    uuid case_id FK
    decimal rate_amount
    text rate_unit
    decimal units_worked
    decimal amount_paid
    text period_text
    enum source
    text note
  }
  financial_analyses {
    uuid id PK
    uuid case_id FK
    text method_version
    json inputs
    json results
    json discrepancies
    bool has_discrepancy
  }
  evidence_documents {
    uuid id PK
    uuid case_id FK
    uuid intake_session_id FK
    enum kind
    encrypted original_filename
    text storage_key UK
    text mime_type
    int size_bytes
    text sha256
    enum uploaded_by_kind
    uuid uploaded_by_id FK
    text language_hint
    bool is_handwritten
    int page_number
    int total_pages
    enum status
    json issues
    bool approved_for_legal
    uuid approved_by_id FK
    encrypted transcript
    text transcript_method
  }
```

</details>

## Legal

![Legal](images/database-5.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  cases ||--o{ legal_referrals : case_id
  legal_referrals ||--o{ lawyer_assignments : referral_id
  legal_referrals ||--o{ lawyer_action_logs : referral_id
  legal_referrals ||--o{ legal_reviews : referral_id
  cases ||--o{ legal_drafts : case_id
  legal_referrals |o--o{ legal_drafts : referral_id
  legal_referrals ||--o{ legal_documents : referral_id
  legal_referrals ||--o{ legal_followups : referral_id
  legal_referrals ||--o{ escalation_records : referral_id
  lawyer_assignments |o--o{ escalation_records : assignment_id
  legal_referrals ||--o{ court_filing_records : referral_id
  legal_drafts ||--o{ court_filing_records : draft_id
  consent_records |o--o{ court_filing_records : consent_id
  cases ||--o{ consent_records : case_id
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  legal_referrals {
    uuid id PK
    uuid case_id FK
    enum status
    timestamp referred_at
    uuid referred_by_id FK
    uuid current_lawyer_id FK
    bool share_identity
    json brief
    timestamp acknowledged_at
    timestamp last_meaningful_action_at
    int sla_days
    timestamp due_at
    timestamp overdue_since
    int escalation_level
    timestamp closed_at
    text closure_note
  }
  lawyer_assignments {
    uuid id PK
    uuid referral_id FK
    uuid lawyer_id FK
    uuid assigned_by_id FK
    timestamp assigned_at
    timestamp acknowledged_at
    timestamp ended_at
    text end_reason
  }
  lawyer_action_logs {
    uuid id PK
    uuid referral_id FK
    uuid actor_id FK
    enum action
    bool is_meaningful
    encrypted details
    timestamp at
  }
  legal_reviews {
    uuid id PK
    uuid referral_id FK
    uuid lawyer_id FK
    timestamp at
    text review_type
    json determinations
    encrypted conclusion
  }
  legal_drafts {
    uuid id PK
    uuid case_id FK
    uuid referral_id FK
    enum kind
    text title
    encrypted body
    int version
    uuid parent_id FK
    json citations
    json quality_findings
    enum status
    enum created_by_kind
    uuid created_by_id FK
    uuid approved_by_id FK
    timestamp approved_at
    text approval_comment
  }
  legal_documents {
    uuid id PK
    uuid referral_id FK
    text title
    text kind
    text storage_key UK
    text mime_type
    int size_bytes
    text sha256
    uuid uploaded_by_id FK
  }
  legal_followups {
    uuid id PK
    uuid referral_id FK
    date due_on
    text purpose
    timestamp completed_at
    uuid created_by_id FK
  }
  escalation_records {
    uuid id PK
    timestamp silent_since
    uuid referral_id FK
    uuid assignment_id FK
    int level
    timestamp raised_at
    text reason
    json recommendations
    encrypted brief
    enum status
    text chosen_pathway
    uuid decided_by_id FK
    timestamp decided_at
    text decision_note
  }
  court_filing_records {
    uuid id PK
    uuid referral_id FK
    uuid draft_id FK
    enum recipient_type
    text recipient_name
    text procedure_type
    enum status
    json determinations
    uuid consent_id FK
    uuid proposed_by_id FK
    uuid approved_by_id FK
    timestamp approved_at
    text approval_comment
    uuid confirmed_by_id FK
    timestamp confirmed_at
    date filed_on
    text filing_number
  }
  consent_records {
    uuid id PK
    uuid worker_id FK
    uuid case_id FK
    enum scope
    bool granted
    text purpose
    text method
    enum language
    uuid recorded_by_id FK
    timestamp recorded_at
    timestamp withdrawn_at
  }
  legal_references {
    uuid id PK
    text act_code
    text act_name
    text jurisdiction
    text section
    text heading
    text summary
    text exact_text
    enum text_status
    enum status
    text status_note
    text source_url
    json alt_source_urls
    text issuing_authority
    date effective_date
    text amendment_history
    text document_version
    date last_verified_on
    timestamp retrieved_at
    text source_sha256
    json topics
    text keywords
  }
```

</details>

## Lawyer applications, organisations and follow-ups

![Lawyer applications, organisations and follow-ups](images/database-6.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  users |o--o{ cases : assigned_to_id
  users |o--o{ lawyer_applications : decided_by_id
  users |o--o{ lawyer_applications : user_id
  lawyer_applications ||--o{ lawyer_application_files : application_id
  users |o--o{ directory_entries : added_by_id
  directory_entries ||--o{ directory_contacts : entry_id
  users ||--o{ directory_contacts : by_id
  cases ||--o{ case_followups : case_id
  users |o--o{ case_followups : assigned_to_id
  directory_entries |o--o{ case_followups : entry_id
  rehabilitation_tasks |o--o{ case_followups : task_id
  users |o--o{ case_followups : done_by_id
  users |o--o{ case_followups : created_by_id
  cases ||--o{ case_records : case_id
  evidence_documents |o--o{ case_records : evidence_id
  users ||--o{ case_records : added_by_id
  users |o--o{ rehabilitation_tasks : assigned_to_id
  directory_entries |o--o{ rehabilitation_tasks : entry_id
  cases |o--o{ evidence_documents : case_id
  users |o--o{ evidence_documents : uploaded_by_id
  users |o--o{ evidence_documents : approved_by_id
  users {
    uuid id PK
    text email UK
    text full_name
    text password_hash
    uuid role_id FK
    uuid organisation_id FK
    bool is_active
    int failed_logins
    timestamp locked_until
    timestamp last_login_at
    int token_version
  }
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  lawyer_applications {
    uuid id PK
    text reference UK
    text token_hash UK
    enum status
    text email
    text password_hash
    text full_name
    text district
    json districts_served
    json practice_areas
    json languages
    int years_in_practice
    int capacity
    date licence_valid_until
    encrypted details
    json checks
    timestamp submitted_at
    timestamp decided_at
    uuid decided_by_id FK
    text decision_note
    uuid user_id FK
  }
  lawyer_application_files {
    uuid id PK
    uuid application_id FK
    enum kind
    encrypted original_filename
    text storage_key UK
    text mime_type
    int size_bytes
    text sha256
    encrypted text_read
  }
  directory_entries {
    uuid id PK
    enum kind
    text name
    text office
    text district
    text taluka
    text address
    decimal latitude
    decimal longitude
    json districts_served
    json needs
    text about
    text who_for
    text conditions
    json phones
    text email
    text website
    text hours
    json details
    text source_url
    text source_name
    date checked_on
    text caution
    enum status
    bool is_public
    text seed_key UK
    uuid added_by_id FK
  }
  directory_contacts {
    uuid id PK
    uuid entry_id FK
    timestamp at
    enum channel
    text spoke_to
    text outcome
    date next_on
    uuid by_id FK
  }
  case_followups {
    uuid id PK
    uuid case_id FK
    enum kind
    text title
    date due_on
    enum status
    uuid assigned_to_id FK
    uuid entry_id FK
    uuid task_id FK
    text outcome
    timestamp done_at
    uuid done_by_id FK
    uuid created_by_id FK
    text auto_key
  }
  case_records {
    uuid id PK
    uuid case_id FK
    enum kind
    text title
    date recorded_on
    text taken_by
    encrypted text
    json figures
    uuid evidence_id FK
    uuid added_by_id FK
  }
  rehabilitation_tasks {
    uuid id PK
    uuid plan_id FK
    text template_key
    enum category
    text title
    text description
    enum status
    date due_on
    uuid assigned_to_id FK
    text outcome_note
    timestamp completed_at
    uuid entry_id FK
  }
  evidence_documents {
    uuid id PK
    uuid case_id FK
    uuid intake_session_id FK
    enum kind
    encrypted original_filename
    text storage_key UK
    text mime_type
    int size_bytes
    text sha256
    enum uploaded_by_kind
    uuid uploaded_by_id FK
    text language_hint
    bool is_handwritten
    int page_number
    int total_pages
    enum status
    json issues
    bool approved_for_legal
    uuid approved_by_id FK
    encrypted transcript
    text transcript_method
  }
```

</details>

## Rehabilitation, notifications, agents and audit

![Rehabilitation, notifications, agents and audit](images/database-7.png)

<details><summary>Diagram source</summary>

```mermaid
erDiagram
  cases ||--o| rehabilitation_plans : case_id
  rehabilitation_plans ||--o{ rehabilitation_tasks : plan_id
  cases |o--o{ notifications : case_id
  cases ||--o{ workflow_runs : case_id
  cases |o--o{ agent_executions : case_id
  workflow_runs |o--o{ agent_executions : workflow_run_id
  agent_executions ||--o{ agent_messages : execution_id
  cases |o--o{ agent_messages : case_id
  cases {
    uuid id PK
    text reference UK
    text access_code_hash
    uuid worker_id FK
    uuid organisation_id FK
    uuid assigned_to_id FK
    enum status
    enum priority_level
    decimal priority_score
    bool immediate_danger
    text work_type
    text district
    bool wants_legal_help
    timestamp submitted_at
    timestamp closed_at
    text closure_reason
    date retention_review_on
  }
  rehabilitation_plans {
    uuid id PK
    uuid case_id FK
    text summary
    text disclaimer
  }
  rehabilitation_tasks {
    uuid id PK
    uuid plan_id FK
    text template_key
    enum category
    text title
    text description
    enum status
    date due_on
    uuid assigned_to_id FK
    text outcome_note
    timestamp completed_at
    uuid entry_id FK
  }
  notifications {
    uuid id PK
    uuid user_id FK
    uuid case_id FK
    uuid referral_id FK
    text kind
    enum severity
    text title
    text body
    text dedupe_key
    timestamp read_at
  }
  workflow_runs {
    uuid id PK
    uuid case_id FK
    enum status
    text current_step
    json failed_steps
    text triggered_by
    timestamp finished_at
  }
  agent_executions {
    uuid id PK
    uuid case_id FK
    uuid workflow_run_id FK
    text agent_code
    text agent_name
    text mode
    int attempt
    enum status
    timestamp started_at
    int duration_ms
    json output
    text error
  }
  agent_messages {
    uuid id PK
    uuid execution_id FK
    uuid case_id FK
    text from_agent
    text to_agent
    text content
    timestamp at
  }
  audit_logs {
    int id PK
    timestamp at
    enum actor_kind
    uuid actor_id
    text actor_label
    text action
    text entity_type
    text entity_id
    uuid case_id
    json details
    text prev_hash
    text entry_hash
  }
```

</details>
