package io.github.realink

import kotlinx.coroutines.flow.MutableStateFlow

sealed interface LinkStatus {
    data object Unpaired : LinkStatus
    data object Searching : LinkStatus
    data class Connected(val pc: String) : LinkStatus
    data object WrongPc : LinkStatus
}

object LinkState {
    val status = MutableStateFlow<LinkStatus>(LinkStatus.Unpaired)
}
