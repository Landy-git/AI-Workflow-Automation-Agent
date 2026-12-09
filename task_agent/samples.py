SAMPLES = {
    "Customer email": (
        "Hi team,\n\n"
        "After we upgraded the payment service, our callback endpoint occasionally times out "
        "and order statuses are not updated in time. A few customers have already complained. "
        "Could you have Alex investigate and fix this before November 27? Please share the root "
        "cause once it is resolved. This affects this week's renewal campaign, so it is urgent.\n\n"
        "We can also consider adding an order-status reconciliation job later.\n\n"
        "Thanks,\nDaniel"
    ),
    "Internal request": (
        "The new console is launching next week. Product asked us to add a 7-day task completion "
        "chart to the overview page and remove the old export button. The design files are on the "
        "shared drive.\n\n"
        "Mia will own this. A reviewable version by November 25 is fine; it is not urgent."
    ),
    "Meeting notes": (
        "Meeting notes, November 21:\n"
        "1. Support reported that CSV exports from the ticketing system show garbled text. "
        "Fix this week. David is the owner.\n"
        "2. Mobile adaptation will start next month; do not schedule it yet.\n"
        "3. The analytics dashboard loads slowly. Consider adding caching and log it as an improvement."
    ),
}

DEFAULT_SAMPLE = SAMPLES["Customer email"]
