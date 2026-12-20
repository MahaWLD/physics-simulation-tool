"""On-screen messages must not pile up, and each must stay for 10 seconds from when it appears.

The method is called on a plain stand-in object holding only the attributes it uses, as a
SimulatorPage cannot be used without initialising its Qt window. The USEREVENT branch lives
inside run(), which needs the real window, so its removal of the message is a manual check.
"""
import time

import pygame
import pytest

import pygameUI
from Pages.simulator_page import SimulatorPage


def is_message(button):
    """Messages are the only black text buttons with white text on the simulator page."""
    return isinstance(button, pygameUI.TextButton) and button.colour == "black" and button.font_colour == "white"


class FakePage:
    def show_message(self, text):
        SimulatorPage._SimulatorPage__show_message_box(self, text)


@pytest.fixture
def page(window):
    page = FakePage()
    page._WIDTH = 1600
    page.other_button = pygameUI.TextButton((0, 0), 100, 50, "Other", "white", 20)
    page.buttons = [page.other_button]
    return page


@pytest.fixture
def timer_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: calls.append((args, kwargs)))
    return calls


def test_new_message_replaces_the_current_one(page, timer_calls):
    page.show_message("First message")
    page.show_message("Second message")

    messages = [b for b in page.buttons if is_message(b)]
    assert len(messages) == 1
    assert messages[0].text == "Second message"
    assert page.message_box is messages[0]
    assert page.other_button in page.buttons  # other buttons are left alone


def test_message_timer_is_one_shot_and_restarted_for_each_message(page, timer_calls):
    page.show_message("First message")
    page.show_message("Second message")

    expected = ((pygame.USEREVENT, 10000), {"loops": 1})
    assert timer_calls == [expected, expected]


def test_message_look_and_position_unchanged(page, timer_calls):
    page.show_message("Simulation restarted")

    box = page.message_box
    text_width = box.font.render(box.text, True, box.font_colour).get_width()
    assert (box.height, box.font_size) == (40, 24)
    assert box.width == text_width + 25
    assert box.pos == (1600 // 2 - text_width // 2, 125)


def test_timer_fires_once_with_real_pygame(page, monkeypatch):
    """Same call as the page makes, shortened to 50 ms: the event must arrive once, not repeatedly."""
    real_set_timer = pygame.time.set_timer
    monkeypatch.setattr(pygame.time, "set_timer",
                        lambda event, millis, **kwargs: real_set_timer(event, 50, **kwargs))
    pygame.event.clear()
    try:
        page.show_message("Short message")
        fired = 0
        end = time.monotonic() + 0.4
        while time.monotonic() < end:
            fired += len(pygame.event.get(pygame.USEREVENT))
            time.sleep(0.01)
        assert fired == 1
    finally:
        real_set_timer(pygame.USEREVENT, 0)
        pygame.event.clear()
