package app

fun pong(n: Int): Int = if (n <= 0) 0 else 2 + ping(n - 1)
