package io.github.realink

/** The one-time permissions, in the order the app asks for them. Pure, so it runs in JVM tests. */
object Steps {
    data class Step(val id: String, val title: String, val chip: String, val reason: String, val hint: String = "")

    val ALL = listOf(
        Step("notify", "Let PhoneDesk show its status", "Status",
            "So your PC can ring this phone and you can see the link is on."),
        Step("listener", "Show phone notifications on your PC", "Notifications",
            "Your PC lists, answers and clears them.",
            "If the switch is grey: Settings › Apps › PhoneDesk › ⋮ › Allow restricted settings."),
        Step("data", "Messages, calls and contacts", "Messages",
            "Read and send SMS, see call history and names, and the mobile signal."),
        Step("photos", "Recent photos", "Photos", "Browse and copy your latest photos on the PC."),
        Step("dnd", "Silent mode from your PC", "Silent mode", "Switch do not disturb and silent from the PC."),
        Step("control", "Control this phone from your PC", "Control",
            "Clicks and typing on the PC's view of this screen reach the phone.",
            "Turn on PhoneDesk under Installed apps. If it is grey: Settings › Apps › PhoneDesk › ⋮ › Allow restricted settings."),
        Step("usage", "Recent apps on your PC", "Recent apps",
            "The Apps tab on the PC lists the apps you used last."),
        Step("files", "Browse phone files from your PC", "Files",
            "The Files tab on the PC opens, saves and adds files on this phone.",
            "Turn on All files access for PhoneDesk."),
        Step("battery", "Stay connected in the background", "Background",
            "Android stops apps it thinks are idle; this keeps the link alive."),
    )

    data class State(val next: Step?, val done: List<Step>, val left: Int)

    fun state(granted: Map<String, Boolean>): State {
        val missing = ALL.filter { granted[it.id] != true }
        return State(missing.firstOrNull(), ALL - missing.toSet(), missing.size)
    }

    fun headline(left: Int) = when (left) {
        0 -> "All set"
        1 -> "One step left"
        else -> "$left steps left"
    }
}
