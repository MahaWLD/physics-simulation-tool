"""A new object or cannon that is waiting for the user to click where it goes.

The forms make a Placement and give it to Simulation.start_placing. The simulator page's frame loop then draws its
outline at the mouse each frame, and hands it the next click in the scene, or cancels it when Esc is pressed.
"""
from types import SimpleNamespace

import pygame

from scene_drawing import CANNON_IMAGE_PATH

OUTLINE_COLOUR = (20, 25, 35)
OUTLINE_WIDTH = 2   # pixels


class Placement:
    def __init__(self, kind, add, radius=None, width=None, height=None):
        """kind: "ball", "block" or "cannon". add: called with the click's position, in screen pixels, to add it to
        the scene. radius, or width and height: a ball's or block's size in metres, for its outline."""
        self.kind = kind
        self.add = add
        self.__radius, self.__width, self.__height = radius, width, height
        self.prompt = f"Choose where to place the {kind}, or press Esc to cancel"
        # a click only places it once the simulator has shown a frame with it waiting, so a click made before then,
        # such as the one that chose it, can't be taken for its position
        self.ready = False

        if kind == "cannon":
            image = pygame.image.load(CANNON_IMAGE_PATH)
            self.__cannon_outline = pygame.mask.from_surface(image).outline()   # its edge, in the image's pixels

    def draw_outline(self, surface, simulation, position):
        """Draw where it would go if the user clicked at position, in screen pixels."""
        x, y = position
        length = simulation.transform.length_to_screen
        if self.kind == "ball":
            pygame.draw.circle(surface, OUTLINE_COLOUR, position, length(self.__radius), OUTLINE_WIDTH)
        elif self.kind == "block":
            rect = pygame.Rect(0, 0, length(self.__width), length(self.__height))
            rect.center = position
            pygame.draw.rect(surface, OUTLINE_COLOUR, rect, OUTLINE_WIDTH)
        else:   # a cannon always stands on the ground, so only how far across the mouse is matters
            across, _ = simulation.transform.screen_to_world((x, 0))
            left, top = simulation.drawer.cannon_rect(simulation.scene, SimpleNamespace(x=across)).topleft
            points = [(left + px, top + py) for px, py in self.__cannon_outline]
            pygame.draw.lines(surface, OUTLINE_COLOUR, True, points, OUTLINE_WIDTH)
