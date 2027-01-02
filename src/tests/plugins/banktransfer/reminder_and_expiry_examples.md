# Examples of payment reminders and order expiry

Reminders are for orders that are at least 12 hours old, and have at most 4 days left to pay. Statements are imported at
noon on each import day. All dates are in January 2027.

The tests in `test_wait_for_import.py` check every row.

| Time to pay | Expiry delay | Import days | Ordered      | Reminder sent | Payment due  | Expiry due   | Expired      |
|-------------|--------------|-------------|--------------|---------------|--------------|--------------|--------------|
| 30 minutes  | 0 days       | weekdays    | Mon 11 20:00 | never         | Mon 11 20:30 | Mon 11 20:30 | Tue 12 13:00 |
| 30 minutes  | 2 days       | weekdays    | Mon 11 20:00 | never         | Mon 11 20:30 | Wed 13 23:59 | Thu 14 13:00 |
| 30 minutes  | 2 days       | weekdays    | Fri 15 20:00 | never         | Fri 15 20:30 | Mon 18 23:59 | Tue 19 13:00 |
| 2 days      | 0 days       | weekdays    | Mon 11 20:00 | Tue 12 13:00  | Wed 13 23:59 | Wed 13 23:59 | Thu 14 13:00 |
| 2 days      | 5 days       | weekdays    | Mon 11 20:00 | Tue 12 13:00  | Wed 13 23:59 | Mon 18 23:59 | Tue 19 13:00 |
| 2 days      | 5 days       | weekdays    | Mon 11 23:00 | Tue 12 13:00  | Wed 13 23:59 | Mon 18 23:59 | Tue 19 13:00 |
| 2 days      | 5 days       | weekdays    | Tue 12 00:00 | Wed 13 13:00  | Thu 14 23:59 | Tue 19 23:59 | Wed 20 13:00 |
| 2 days      | 5 days       | weekdays    | Fri 15 20:00 | Mon 18 13:00  | Mon 18 23:59 | Mon 25 23:59 | Tue 26 13:00 |
| 2 days      | 5 days       | Mon Thu     | Mon 11 20:00 | never         | Wed 13 23:59 | Mon 18 23:59 | Thu 21 13:00 |
| 4 days      | 5 days       | Mon Thu     | Mon 11 20:00 | Thu 14 13:00  | Fri 15 23:59 | Wed 20 23:59 | Thu 21 13:00 |
| 4 days      | 5 days       | Tue Fri     | Mon 11 20:00 | Tue 12 13:00  | Fri 15 23:59 | Wed 20 23:59 | Fri 22 13:00 |
| 10 days     | 0 days       | weekdays    | Mon 11 20:00 | Mon 18 13:00  | Thu 21 23:59 | Thu 21 23:59 | Fri 22 13:00 |
