package app.util

typealias Name = String

const val PREFIX = "id-"

inline fun <T> twice(f: () -> T): Pair<T, T> = Pair(f(), f())
