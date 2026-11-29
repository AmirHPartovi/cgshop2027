#include <stdio.h>
#include "/Applications/kont72/include/kont.h"

int main(void) {
    kont_env *env = NULL;
    char banner[KONT_BUFFSIZE];
    char license[KONT_BUFFSIZE];
    char ret[KONT_BUFFSIZE];
    int code = KONT_CreateEnvWithPath("/Applications/kont72/bin", &env);
    printf("create_env_code=%d\n", code);
    if (KONT_GetBanner(banner, KONT_BUFFSIZE) == KONT_RETCODE_OK) {
        printf("banner=%s\n", banner);
    }
    if (code == KONT_RETCODE_OK && env != NULL) {
        KONT_GetLicenseMsg(env, license, KONT_BUFFSIZE);
        printf("license_msg=%s\n", license);
        KONT_CloseEnv(&env);
        KONT_DeleteEnv(&env);
    } else {
        KONT_GetLicenseMsg(NULL, license, KONT_BUFFSIZE);
        printf("license_msg=%s\n", license);
        KONT_GetRetcodeMsg(code, ret, KONT_BUFFSIZE);
        printf("retcode_msg=%s\n", ret);
    }
    return code == KONT_RETCODE_OK ? 0 : 1;
}
