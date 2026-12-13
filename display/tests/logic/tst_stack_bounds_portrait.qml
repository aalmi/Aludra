import ".."

// The card of the stack stays inside its room while it moves, below the photo (800 x 1280).
Harness {
    id: harness

    width: 800
    height: 1280

    StackBoundsCase {
        harness: harness
    }
}
