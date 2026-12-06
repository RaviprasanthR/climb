"""Reading application emails of every kind, by their wording and not by their sender (007).

Pure code: no database, no network. The pieces run in this order on one email: ``quoted`` (cut
earlier messages), ``confirmations.cut`` (cut the person's own details), ``gate`` (is it about the
person's own application), ``events`` (which step), ``parts`` (company, role, round) and ``when``
(the interview time). ``key`` names one email so it is applied once, even when it is read again.
"""
