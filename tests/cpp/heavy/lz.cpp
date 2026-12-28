extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
unsigned char in[4000000];
int head[65536];
int main() {
    unsigned int x = 12345;
    for (int i = 0; i < 4000000; i++) { x = x * 1103515245u + 12345u; in[i] = (i % 200 < 150 && i > 200) ? in[i - 200] : ((x >> 16) & 15) + 'a'; }
    long total = 0;
    for (int rep = 0; rep < 5; rep++) {
        for (int i = 0; i < 65536; i++) head[i] = -1;
        int i = 0;
        while (i < 4000000 - 4) {
            unsigned int key = in[i] | (in[i + 1] << 8) | (in[i + 2] << 16) | (static_cast<unsigned int>(in[i + 3]) << 24);
            int h = (key * 2654435761u) >> 16;
            int c = head[h]; head[h] = i;
            int len = 0;
            if (c >= 0) while (i + len < 4000000 && in[c + len] == in[i + len] && len < 255) len++;
            if (len >= 4) { total += 3; i += len; } else { total += 1; i++; }
        }
    }
    show(total);
    return 0;
}
