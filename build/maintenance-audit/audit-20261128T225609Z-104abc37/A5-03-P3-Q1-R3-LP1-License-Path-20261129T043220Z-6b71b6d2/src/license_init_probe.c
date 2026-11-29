#include <stdio.h>
#include <string.h>
#include <kont.h>

static const char *license_message_class(const char *message) {
    if (strstr(message, "invalid license") != NULL ||
        strstr(message, "Invalid license") != NULL) {
        return "invalid_license";
    }
    if (strstr(message, "No license found") != NULL ||
        strstr(message, "no license found") != NULL) {
        return "license_not_found";
    }
    if (strstr(message, "Missing Files") != NULL ||
        strstr(message, "missing files") != NULL) {
        return "missing_files";
    }
    if (strstr(message, "Invalid Signature") != NULL ||
        strstr(message, "invalid signature") != NULL) {
        return "invalid_signature";
    }
    if (strstr(message, "expired") != NULL ||
        strstr(message, "Expired") != NULL) {
        return "expired";
    }
    if (message[0] == '\0') {
        return "empty";
    }
    return "other_redacted";
}

int main(int argc, char **argv) {
    kont_env *env = NULL;
    char banner[KONT_BUFFSIZE] = {0};
    char retcode_message[KONT_BUFFSIZE] = {0};
    char license_message[KONT_BUFFSIZE] = {0};

    if (argc != 2) {
        fprintf(stderr, "usage: license_init_probe <documented-license-directory>\n");
        return 64;
    }

    int code = KONT_CreateEnvWithPath(argv[1], &env);
    KONT_GetBanner(banner, KONT_BUFFSIZE);
    KONT_GetRetcodeMsg(code, retcode_message, KONT_BUFFSIZE);
    printf("banner=%s\n", banner);
    printf("create_env_code=%d\n", code);
    printf("retcode_message=%s\n", retcode_message);

    if (env != NULL) {
        KONT_GetLicenseMsg(env, license_message, KONT_BUFFSIZE);
        printf("license_message_class=%s\n",
               license_message_class(license_message));
        KONT_CloseEnv(&env);
        KONT_DeleteEnv(&env);
    } else {
        printf("license_message_class=unavailable_without_environment\n");
    }
    return code == KONT_RETCODE_OK ? 0 : 1;
}
