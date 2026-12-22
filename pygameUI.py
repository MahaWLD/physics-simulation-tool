import pygame
from abc import ABC, abstractmethod


class Button(ABC):
    def __init__(self, pos, width, height, function=None):
        self.pos = pos
        self.width = width
        self.height = height
        self.function = function

    @abstractmethod
    def draw(self, screen):
        pass

    def contains(self, position):
        x, y = position
        return self.pos[0] <= x <= self.pos[0] + self.width and self.pos[1] <= y <= self.pos[1] + self.height

    def clicked(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                if self.contains(event.pos):
                    if self.function:
                        self.function()


class TextButton(Button):
    def __init__(self, pos, width, height, text, colour, font_size, font_colour=(0, 0, 0), function=None):
        super().__init__(pos, width, height, function)
        self.text = text
        self.colour = colour
        self.font_size = font_size
        self.font_colour = font_colour
        self.font = pygame.font.SysFont("Calibre", self.font_size)

    def draw(self, screen):
        # fill
        pygame.draw.rect(screen, self.colour, (self.pos[0], self.pos[1], self.width, self.height))
        # border
        pygame.draw.rect(screen, "black", (self.pos[0], self.pos[1], self.width, self.height), 1)
        text = self.font.render(self.text, True, self.font_colour)
        text_surface = self.font.render(self.text, True, self.font_colour)
        text_width, text_height = text_surface.get_size()
        text_pos = (self.pos[0] + (self.width - text_width) // 2,
                    self.pos[1] + (self.height - text_height) // 2)
        screen.blit(text, text_pos)


class IconButton(Button):
    def __init__(self, pos, width, height, image_path, function=None, enabled_when=None):
        super().__init__(pos, width, height, function)
        self.width = width
        self.height = height
        self.image_path = image_path
        # enabled_when is an optional function that says whether the button can be used now. It's checked each
        # time the button is drawn. A disabled button is drawn faded, but clicking it still calls its function,
        # so the page can say why nothing happened
        self.enabled_when = enabled_when
        self.update_image()

    def is_enabled(self):
        return self.enabled_when is None or self.enabled_when()

    def draw(self, screen):
        if self.is_enabled():
            screen.blit(self.image, self.pos)
        else:
            screen.blit(self.faded_image, self.pos)

    def update_image(self):
        self.image = pygame.image.load(self.image_path)
        self.image = pygame.transform.scale(self.image, (self.width, self.height))
        self.faded_image = self.image.copy()
        self.faded_image.set_alpha(60)  # about a quarter as opaque


class Label(Button):
    # text that can't be clicked. It goes in the page's list of buttons so it's drawn with them, but it has
    # no size or function, so clicks do nothing. get_text is called each time it's drawn, so the text stays
    # up to date
    def __init__(self, pos, get_text, font_size, font_colour=(0, 0, 0)):
        super().__init__(pos, 0, 0)
        self.get_text = get_text
        self.font_colour = font_colour
        self.font = pygame.font.SysFont("Calibre", font_size)

    def draw(self, screen):
        screen.blit(self.font.render(self.get_text(), True, self.font_colour), self.pos)
