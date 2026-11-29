#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <kont.h>

static int contains_case_insensitive(const char *text, const char *needle) {
    size_t needle_len = strlen(needle);
    if (needle_len == 0) return 1;
    for (const char *p = text; *p != '\0'; ++p) {
        if (strncasecmp(p, needle, needle_len) == 0) return 1;
    }
    return 0;
}

static const char *classify_license_message(const char *message) {
    if (contains_case_insensitive(message, "no license found") ||
        contains_case_insensitive(message, "missing files") ||
        contains_case_insensitive(message, "not found")) {
        return "license_not_found";
    }
    if (contains_case_insensitive(message, "access denied") ||
        contains_case_insensitive(message, "permission denied")) {
        return "access_denied";
    }
    if (contains_case_insensitive(message, "invalid signature")) {
        return "invalid_signature";
    }
    if (contains_case_insensitive(message, "version mismatch") ||
        contains_case_insensitive(message, "wrong version")) {
        return "version_mismatch";
    }
    if (contains_case_insensitive(message, "expired")) return "expired";
    if (contains_case_insensitive(message, "hardware") ||
        contains_case_insensitive(message, "machine")) {
        return "hardware_or_machine_binding";
    }
    if (contains_case_insensitive(message, "invalid license")) {
        return "invalid_license_generic";
    }
    return message[0] == '\0' ? "empty" : "other_redacted";
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "usage: license_matrix_probe <default|explicit> [license-directory]\n");
        return 64;
    }

    int explicit_path = strcmp(argv[1], "explicit") == 0;
    if ((!explicit_path && strcmp(argv[1], "default") != 0) ||
        (explicit_path && argc != 3) || (!explicit_path && argc != 2)) {
        fprintf(stderr, "invalid probe mode or argument count\n");
        return 64;
    }

    kont_env *env = NULL;
    char banner[KONT_BUFFSIZE] = {0};
    char retcode_message[KONT_BUFFSIZE] = {0};
    char license_message[KONT_BUFFSIZE] = {0};
    int code = explicit_path
        ? KONT_CreateEnvWithPath(argv[2], &env)
        : KONT_CreateEnv(&env);

    KONT_GetBanner(banner, KONT_BUFFSIZE);
    KONT_GetRetcodeMsg(code, retcode_message, KONT_BUFFSIZE);
    const char *license_class = "unavailable_without_environment";
    int license_message_code = -1;
    if (env != NULL) {
        license_message_code = KONT_GetLicenseMsg(env, license_message, KONT_BUFFSIZE);
        license_class = classify_license_message(license_message);
        KONT_CloseEnv(&env);
        KONT_DeleteEnv(&env);
    }

    printf("banner=%s\n", banner);
    printf("mode=%s\n", explicit_path ? "explicit" : "default");
    printf("create_env_code=%d\n", code);
    printf("retcode_message=%s\n", retcode_message);
    printf("home_visible=%s\n", getenv("HOME") != NULL ? "yes" : "no");
    printf("kont_license_dir_visible=%s\n",
           getenv("KONT_LICENSE_DIR") != NULL ? "yes" : "no");
    printf("license_message_code=%d\n", license_message_code);
    printf("license_message_class=%s\n", license_class);
    return code == KONT_RETCODE_OK ? 0 : 1;
}
