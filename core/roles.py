"""Role titles that appear in the history's publisher column instead of a person (decisions log, role titles).

Code -> label shown on the Import screen. A check-out made to a role is stored with `assignments.checkout_role` set
to its code ('co': CO visit work). Add a role here when another one turns up; docs and code write "CO", never the
full title.
"""

ROLES: dict[str, str] = {"co": "CO"}
