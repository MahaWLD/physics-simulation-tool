class ActionNode:
    def __init__(self, action, data):
        self.action = action
        self.data = data
        self.next = None
        self.prev = None

# use 5 as max length - if list >= 5, delete the oldest action and then add action
# the null node stays at the bottom (the head) permanently and is not counted in the length
# undo - move pointer down - so actions can be undone 5 times
# if pointer is at the bottom and action is added, move pointer to the action
# if an action is added after undoing, the undone actions are discarded, so they can't be redone


class UndoRedoList:  # linked list
    def __init__(self):
        self.null_node = ActionNode(None, None)  # sentinel - never deleted, so the oldest action can be undone
        self.head = self.null_node
        self.current = self.null_node
        self.MAX_LENGTH = 5  # number of actions, not counting the null node

    def append(self, action, data):
        new_node = ActionNode(action, data)  # aggregation

        # discard any undone actions after the pointer first, so they don't count towards the length
        self.current.next = None
        if self.len() >= self.MAX_LENGTH:
            self.delete_oldest()
        self.current.next = new_node  # swap
        new_node.prev = self.current
        self.current = new_node

    def len(self):  # number of actions, not counting the null node
        count = 0
        current = self.head.next
        while current:
            count += 1
            current = current.next
        return count

    def delete_oldest(self):
        # the oldest action is the node after the null node (the null node itself always stays)
        oldest = self.head.next

        # check if list is empty
        if oldest is None:
            return

        self.head.next = oldest.next  # make the second action the oldest
        if oldest.next:
            oldest.next.prev = self.head
        oldest.next = None  # remove references to node
        oldest.prev = None

    def can_undo(self):  # the pointer is on an action, not the null node
        return self.current.prev is not None

    def can_redo(self):  # an undone action comes after the pointer
        return self.current.next is not None

    def undo(self):
        if self.can_undo():
            self.current = self.current.prev
            return self.current.next.action, self.current.next.data
        else:
            return None, None  # nothing to undo: the caller tells the user

    def redo(self):
        if self.can_redo():
            self.current = self.current.next
            return self.current.action, self.current.data
        else:
            return None, None  # nothing to redo: the caller tells the user

    def display(self):  # not required: prints every action from the null node to the newest, for debugging
        current = self.head
        while current:
            print(current.action, current.data, end=" ")
            current = current.next
        print()
