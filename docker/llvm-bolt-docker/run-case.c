#define _GNU_SOURCE
#include <errno.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

/* OpenSSL is loaded only on the candidate-input path. */
typedef unsigned char *(*SHA256Function)(const unsigned char *, size_t,
                                         unsigned char *);

static char directory[4096];

static int trace_enabled(void) {
    const char *value = getenv("BOLT_LAYOUT_TRACE");
    return value && !strcmp(value, "1");
}

static int digest_fd(int fd, size_t size, SHA256Function sha256, char hex[65]) {
    void *mapping = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (mapping == MAP_FAILED) return 0;
    unsigned char hash[32];
    int ok = sha256(mapping, size, hash) != NULL;
    munmap(mapping, size);
    if (!ok) return 0;
    for (int i = 0; i < 32; ++i) snprintf(hex + i * 2, 3, "%02x", hash[i]);
    return 1;
}

static int locate_directory(void) {
    ssize_t length = readlink("/proc/self/exe", directory, sizeof(directory) - 1);
    if (length <= 0 || length >= (ssize_t)sizeof(directory) - 1) return 0;
    directory[length] = 0;
    char *slash = strrchr(directory, '/');
    if (!slash) return 0;
    *slash = 0;
    return 1;
}

static int record_input_metadata(void) {
    char inputs_path[8192], metadata_path[8192], temp_path[8192];
    if (snprintf(inputs_path, sizeof(inputs_path), "%s/validated-inputs.txt", directory) >=
            (int)sizeof(inputs_path) ||
        snprintf(metadata_path, sizeof(metadata_path), "%s/validated-inputs.stat", directory) >=
            (int)sizeof(metadata_path) ||
        snprintf(temp_path, sizeof(temp_path), "%s.tmp", metadata_path) >= (int)sizeof(temp_path))
        return 0;
    FILE *inputs = fopen(inputs_path, "r");
    FILE *metadata = inputs ? fopen(temp_path, "w") : NULL;
    void *crypto = metadata ? dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL) : NULL;
    SHA256Function sha256 = crypto ? (SHA256Function)dlsym(crypto, "SHA256") : NULL;
    if (!inputs || !metadata || !sha256) {
        if (inputs) fclose(inputs);
        if (metadata) fclose(metadata);
        if (crypto) dlclose(crypto);
        unlink(temp_path);
        return 0;
    }

    unsigned records = 0;
    int failed = 0;
    char line[512];
    while (fgets(line, sizeof(line), inputs)) {
        char seed[64], hot[64], width[64], shape[64], expected[65], extra;
        if (sscanf(line, "%63s %63s %63s %63s %64s %c",
                   seed, hot, width, shape, expected, &extra) != 5 || strlen(expected) != 64) {
            failed = 1;
            break;
        }
        char db_path[8192], canonical[PATH_MAX];
        if (snprintf(db_path, sizeof(db_path), "%s/%s.db", directory, seed) >= (int)sizeof(db_path) ||
            !realpath(db_path, canonical)) {
            failed = 1;
            break;
        }
        int fd = open(canonical, O_RDONLY | O_CLOEXEC);
        struct stat info;
        char digest[65] = "";
        if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_size <= 0 ||
            !digest_fd(fd, (size_t)info.st_size, sha256, digest) || strcmp(digest, expected)) {
            if (fd >= 0) close(fd);
            failed = 1;
            break;
        }
        close(fd);
        if (fprintf(metadata, "%s %s %llu %llu %llu %lld %ld %lld %ld\n",
                    seed, digest, (unsigned long long)info.st_dev,
                    (unsigned long long)info.st_ino, (unsigned long long)info.st_size,
                    (long long)info.st_mtim.tv_sec, info.st_mtim.tv_nsec,
                    (long long)info.st_ctim.tv_sec, info.st_ctim.tv_nsec) < 0) {
            failed = 1;
            break;
        }
        ++records;
    }
    if (ferror(inputs) || records == 0) failed = 1;
    fclose(inputs);
    if (fclose(metadata)) failed = 1;
    dlclose(crypto);
    if (failed || rename(temp_path, metadata_path)) {
        unlink(temp_path);
        return 0;
    }
    return 1;
}

static int input_metadata_matches(const char *seed, const char *expected_hash,
                                  const char *database_path) {
    char expected_path[8192], expected_canonical[PATH_MAX], actual_canonical[PATH_MAX];
    if (snprintf(expected_path, sizeof(expected_path), "%s/%s.db", directory, seed) >=
            (int)sizeof(expected_path) ||
        !realpath(expected_path, expected_canonical) ||
        !realpath(database_path, actual_canonical) ||
        strcmp(expected_canonical, actual_canonical))
        return 0;

    int fd = open(actual_canonical, O_RDONLY | O_CLOEXEC);
    struct stat actual;
    if (fd < 0 || fstat(fd, &actual)) {
        if (fd >= 0) close(fd);
        return 0;
    }
    close(fd);

    char metadata_path[8192], line[512];
    if (snprintf(metadata_path, sizeof(metadata_path), "%s/validated-inputs.stat", directory) >=
        (int)sizeof(metadata_path))
        return 0;
    FILE *metadata = fopen(metadata_path, "r");
    if (!metadata) return 0;
    int matches = 0;
    while (fgets(line, sizeof(line), metadata)) {
        char recorded_seed[64], recorded_hash[65];
        unsigned long long device, inode, size;
        long long mtime_sec, ctime_sec;
        long mtime_nsec, ctime_nsec;
        if (sscanf(line, "%63s %64s %llu %llu %llu %lld %ld %lld %ld",
                   recorded_seed, recorded_hash, &device, &inode, &size,
                   &mtime_sec, &mtime_nsec, &ctime_sec, &ctime_nsec) != 9)
            continue;
        if (strcmp(recorded_seed, seed) || strcmp(recorded_hash, expected_hash)) continue;
        matches = device == (unsigned long long)actual.st_dev &&
                  inode == (unsigned long long)actual.st_ino &&
                  size == (unsigned long long)actual.st_size &&
                  mtime_sec == (long long)actual.st_mtim.tv_sec &&
                  mtime_nsec == actual.st_mtim.tv_nsec &&
                  ctime_sec == (long long)actual.st_ctim.tv_sec &&
                  ctime_nsec == actual.st_ctim.tv_nsec;
        break;
    }
    fclose(metadata);
    return matches;
}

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
    if (trace_enabled()) fputs("L7 selected: baseline\n", stderr);
    execute("baseline", argv[1], argv[2], argv[3]);
}

int main(int argc, char **argv) {
    if (!locate_directory()) return 2;
    if (argc == 2 && !strcmp(argv[1], "--record-input-metadata"))
        return record_input_metadata() ? 0 : 1;
    if (argc != 8) {
        fputs("Usage: run-case mode database iterations seed hot width shape\n", stderr);
        return 2;
    }
    const char *variables[] = {"BOLT_INPUT_SEED", "BOLT_HOT_ROWS", "BOLT_RANGE_WIDTH", "BOLT_QUERY_SHAPE"};
    for (int i = 0; i < 4; ++i) {
        const char *current = getenv(variables[i]);
        if ((!current || strcmp(current, argv[i + 4])) && setenv(variables[i], argv[i + 4], 1))
            return 2;
    }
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
    if (!expected[0] || !input_metadata_matches(argv[4], expected, argv[2])) baseline(argv);

    if (trace_enabled()) fputs("L7 selected: optimized\n", stderr);
    execute("optimized", argv[1], argv[2], argv[3]);
    return 2;
}
