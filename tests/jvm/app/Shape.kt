package app.core

sealed class Shape(val name: String)

internal fun rounded(x: Double): Int = (x + 0.5).toInt()
