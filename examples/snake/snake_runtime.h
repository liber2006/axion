/* Snake game runtime — terminal control for Axion */
#ifndef SNAKE_RUNTIME_H
#define SNAKE_RUNTIME_H

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>
#include <sys/select.h>
#include <time.h>

/* Game state globals */
static int g_width, g_height;
static int g_sx[1000], g_sy[1000]; /* snake segments */
static int g_snake_len;
static int g_food_x, g_food_y;
static int g_score;
static int g_dir; /* 0=up, 1=right, 2=down, 3=left */
static int g_alive;
static struct termios g_orig_termios;

static void ax_setup_terminal(void) {
    struct termios raw;
    tcgetattr(STDIN_FILENO, &g_orig_termios);
    raw = g_orig_termios;
    raw.c_lflag &= ~(ECHO | ICANON);
    raw.c_cc[VMIN] = 0;
    raw.c_cc[VTIME] = 0;
    tcsetattr(STDIN_FILENO, TCSAFLUSH, &raw);
    srand((unsigned)time(NULL));
}

static void ax_restore_terminal(void) {
    tcsetattr(STDIN_FILENO, TCSAFLUSH, &g_orig_termios);
}

static int64_t ax_read_key(void) {
    char c = 0;
    if (read(STDIN_FILENO, &c, 1) == 1) {
        if (c == 27) { /* escape sequence */
            char seq[2];
            if (read(STDIN_FILENO, &seq[0], 1) != 1) return -1;
            if (read(STDIN_FILENO, &seq[1], 1) != 1) return -1;
            if (seq[0] == '[') return seq[1]; /* A=65,B=66,C=67,D=68 */
        }
        return (int64_t)c;
    }
    return -1;
}

static void ax_usleep_ms(int64_t ms) {
    usleep((useconds_t)(ms * 1000));
}

static int64_t ax_rand_int(int64_t max) {
    return (int64_t)(rand() % (int)max);
}

static void ax_clear_screen(void) {
    write(STDOUT_FILENO, "\033[2J", 4);
}

static void ax_move_cursor(int64_t x, int64_t y) {
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "\033[%lld;%lldH", (long long)(y+1), (long long)(x+1));
    write(STDOUT_FILENO, buf, n);
}

static void ax_print_str(const char *s) {
    write(STDOUT_FILENO, s, strlen(s));
}

static void ax_print_int(int64_t v) {
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "%lld", (long long)v);
    write(STDOUT_FILENO, buf, n);
}

static void ax_hide_cursor(void) {
    write(STDOUT_FILENO, "\033[?25l", 6);
}

static void ax_show_cursor(void) {
    write(STDOUT_FILENO, "\033[?25h", 6);
}

#endif /* SNAKE_RUNTIME_H */
