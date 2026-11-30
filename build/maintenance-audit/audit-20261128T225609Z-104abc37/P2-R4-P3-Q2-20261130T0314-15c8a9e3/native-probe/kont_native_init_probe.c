#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <kont.h>

int main(int argc, char **argv)
{
    kont_env *env = NULL;
    char banner[KONT_BUFFSIZE] = {0};
    char retcode_message[KONT_BUFFSIZE] = {0};
    Dl_info library_info;

    if (argc != 2) {
        fprintf(stderr, "usage: kont_native_init_probe <license-directory>\n");
        return 64;
    }

    printf("header_version=%d.%d.%d\n",
           KONT_VERSION_MAJOR, KONT_VERSION_MINOR, KONT_VERSION_TECHNICAL);
    printf("license_directory_argument=%s\n", argv[1]);
    printf("banner_return_code=%d\n", KONT_GetBanner(banner, sizeof(banner)));
    printf("banner=%s\n", banner);

    if (dladdr((const void *)KONT_CreateEnvWithPath, &library_info) != 0 &&
        library_info.dli_fname != NULL) {
        printf("api_symbol_library=%s\n", library_info.dli_fname);
    } else {
        printf("api_symbol_library=unresolved\n");
    }

    int init_code = KONT_CreateEnvWithPath(argv[1], &env);
    KONT_GetRetcodeMsg(init_code, retcode_message, sizeof(retcode_message));
    printf("create_env_return_code=%d\n", init_code);
    printf("create_env_diagnostic=%s\n", retcode_message);
    printf("environment_handle_created=%s\n", env != NULL ? "yes" : "no");

    int close_code = -1;
    int delete_code = -1;
    if (env != NULL) {
        close_code = KONT_CloseEnv(&env);
        delete_code = KONT_DeleteEnv(&env);
    }
    printf("close_env_return_code=%d\n", close_code);
    printf("delete_env_return_code=%d\n", delete_code);
    printf("probe_completed=yes\n");
    return 0;
}
