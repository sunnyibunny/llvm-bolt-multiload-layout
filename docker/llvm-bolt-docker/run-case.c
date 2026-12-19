#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

/* OpenSSL's one-shot SHA-256 API. */
extern unsigned char *SHA256(const unsigned char *, size_t, unsigned char *);

static char directory[4096];

static void execute(const char *name, const char *mode, const char *db, const char *count) {
    char path[8192];
    if (snprintf(path, sizeof(path), "%s/%s", directory, name) >= (int)sizeof(path)) exit(2);
    char *args[] = {path, (char *)mode, (char *)db, (char *)count, NULL};
    execv(path, args);
    perror("execv");
    exit(2);
}

static int sidecar_exists(const char *db) {
    const char *suffixes[] = {"-wal", "-shm", "-journal"};
    char path[8192];
    for (size_t i = 0; i < sizeof(suffixes) / sizeof(suffixes[0]); ++i) {
        if (snprintf(path, sizeof(path), "%s%s", db, suffixes[i]) >= (int)sizeof(path)) return 1;
        if (access(path, F_OK) == 0) return 1;
    }
    return 0;
}

static void baseline(char **argv) {
    fputs("L7 selected: baseline\n", stderr);
    execute("baseline", argv[1], argv[2], argv[3]);
}

int main(int argc, char **argv) {
    if (argc != 8) {
        fputs("Usage: run-case mode database iterations seed hot width shape\n", stderr);
        return 2;
    }
    ssize_t length = readlink("/proc/self/exe", directory, sizeof(directory) - 1);
    if (length <= 0 || length >= (ssize_t)sizeof(directory) - 1) return 2;
    directory[length] = 0;
    char *slash = strrchr(directory, '/');
    if (!slash) return 2;
    *slash = 0;
    const char *variables[] = {"BOLT_INPUT_SEED", "BOLT_HOT_ROWS", "BOLT_RANGE_WIDTH", "BOLT_QUERY_SHAPE"};
    for (int i = 0; i < 4; ++i) if (setenv(variables[i], argv[i + 4], 1)) return 2;
    if (strcmp(argv[1], "range") || strcmp(argv[3], "6000") || sidecar_exists(argv[2]))
        baseline(argv);

    char manifest[8192], line[512], expected[65] = "";
    if (snprintf(manifest, sizeof(manifest), "%s/validated-inputs.txt", directory) >= (int)sizeof(manifest))
        baseline(argv);
    FILE *file = fopen(manifest, "r");
    if (!file) baseline(argv);
    while (fgets(line, sizeof(line), file)) {
        char seed[64], hot[64], width[64], shape[64], hash[65], extra;
        if (sscanf(line, "%63s %63s %63s %63s %64s %c", seed, hot, width, shape, hash, &extra) != 5)
            continue;
        if (!strcmp(seed, argv[4]) && !strcmp(hot, argv[5]) &&
            !strcmp(width, argv[6]) && !strcmp(shape, argv[7]) && strlen(hash) == 64) {
            memcpy(expected, hash, 65);
            break;
        }
    }
    fclose(file);
    if (!expected[0]) baseline(argv);

    int input = open(argv[2], O_RDONLY);
    if (input < 0) baseline(argv);
    char snapshot[] = "/tmp/l7-input-XXXXXX";
    int output = mkstemp(snapshot);
    if (output < 0) { close(input); baseline(argv); }
    char buffer[65536];
    int failed = 0;
    ssize_t count;
    while ((count = read(input, buffer, sizeof(buffer))) > 0) {
        ssize_t offset = 0;
        while (offset < count) {
            ssize_t written = write(output, buffer + offset, (size_t)(count - offset));
            if (written <= 0) { failed = 1; break; }
            offset += written;
        }
        if (failed) break;
    }
    if (count < 0) failed = 1;
    close(input);
    struct stat info;
    unsigned char hash[32];
    char hex[65] = "";
    if (!failed && !fstat(output, &info) && info.st_size > 0) {
        void *mapping = mmap(NULL, (size_t)info.st_size, PROT_READ, MAP_PRIVATE, output, 0);
        if (mapping != MAP_FAILED) {
            if (SHA256(mapping, (size_t)info.st_size, hash))
                for (int i = 0; i < 32; ++i) snprintf(hex + i * 2, 3, "%02x", hash[i]);
            munmap(mapping, (size_t)info.st_size);
        }
    }
    close(output);
    if (strcmp(hex, expected)) { unlink(snapshot); baseline(argv); }

    fputs("L7 selected: optimized\n", stderr);
    pid_t child = fork();
    if (child == 0) execute("optimized", argv[1], snapshot, argv[3]);
    if (child < 0) { unlink(snapshot); baseline(argv); }
    int status;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) { unlink(snapshot); return 2; }
    }
    unlink(snapshot);
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    return 128 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0);
}
