def remove_user_pages(stack):
    """Go back to the login page and remove every page after it: the pages of whoever was signed in.

    Each sign-in adds the user's pages (main menu, saved projects and so on) after the login page, and the pages
    refer to each other by position, so leftover pages from a previous user would be shown to the next one.
    """
    stack.setCurrentIndex(0)
    while stack.count() > 1:
        page = stack.widget(stack.count() - 1)
        stack.removeWidget(page)
        page.deleteLater()
