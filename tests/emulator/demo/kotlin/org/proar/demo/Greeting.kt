// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
package org.proar.demo

fun join(parts: List<String>): String = parts.joinToString("+") { it.uppercase() }
