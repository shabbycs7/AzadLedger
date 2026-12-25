"""Role -> permission map. Stored in the database by the seeder; enforced on every endpoint."""
PERMISSIONS = {
    "case.read": "See operations case list and case details",
    "case.read_assigned_legal": "See only legal referrals assigned to me",
    "case.write": "Edit cases, notes, timeline and evidence",
    "case.assign": "Assign cases to staff",
    "case.close": "Close a case",
    "worker.identity.view": "Unmask worker name, phone, CNIC and exact location (always audited)",
    "claim.review": "Record a human decision on a claim",
    "review.decide": "Approve or return cases waiting for human review",
    "referral.create": "Refer an approved case to the legal team",
    "referral.read_all": "See every legal referral",
    "referral.assign": "Assign or reassign lawyers and decide escalations",
    "legal.act": "Act as the lawyer on an assigned referral",
    "filing.approve": "Approve an external legal submission",
    "rehab.write": "Update rehabilitation plans",
    "kb.read": "Search the legal knowledge base",
    "kb.manage": "Verify or import legal knowledge records",
    "monitoring.run": "Run the monitoring agent on demand",
    "audit.read": "Read audit history and agent logs",
    "admin.users": "Manage staff accounts",
    "admin.settings": "Change priority weights and follow-up targets",
    "lawyer.review": "Check and decide lawyer applications",
    "directory.read": "See organisations, shelters, jobs and services",
    "directory.manage": "Add and change organisations, shelters, jobs and services",
    "directory.contact": "Record contact with an organisation",
    "originals.check": "Check that every original file is unchanged",
}

_OPS = ["case.read", "case.write", "worker.identity.view", "claim.review", "rehab.write", "kb.read", "directory.read", "directory.contact"]

ROLES = {
    "ADMIN": ("Administrator", "Checks lawyers, keeps the list of organisations, manages accounts and settings. Cannot unmask workers or decide legal matters.",
              ["case.read", "kb.read", "kb.manage", "monitoring.run", "audit.read", "admin.users", "admin.settings", "lawyer.review", "directory.read", "directory.manage", "directory.contact", "originals.check"]),
    "NGO_SUPERVISOR": ("NGO supervisor", "Oversees cases, approves human reviews, refers cases to the legal team.",
                       [*_OPS, "case.assign", "case.close", "review.decide", "referral.create", "referral.read_all",
                        "monitoring.run", "audit.read", "originals.check"]),
    "CASEWORKER": ("Caseworker", "Supports workers, records evidence, runs rehabilitation plans.", _OPS),
    "INVESTIGATOR": ("Investigator", "Checks claims, evidence and debt records.", _OPS),
    "LEGAL_COORDINATOR": ("Legal coordinator", "Assigns lawyers, decides escalations, approves external submissions.",
                          ["case.read", "worker.identity.view", "referral.create", "referral.read_all", "referral.assign",
                           "filing.approve", "kb.read", "kb.manage", "monitoring.run", "audit.read", "directory.read"]),
    "LAWYER": ("Lawyer", "Works on referrals assigned to them.", ["case.read_assigned_legal", "legal.act", "kb.read", "directory.read"]),
}
