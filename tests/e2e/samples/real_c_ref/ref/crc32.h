/*
 * Placeholder for the zlib `crc32.h` generated header.
 *
 * Real zlib ships this file as a ~592KB generated CRC table (MAKECRCH output);
 * it is not vendored into the test corpus. `crc32.c` only includes it behind
 * `#ifdef MAKECRCH`, so an empty placeholder is enough for real-corpus checks
 * to resolve the include without changing the parsed program.
 */
