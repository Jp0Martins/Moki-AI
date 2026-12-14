#import <Foundation/Foundation.h>
#import <Security/Security.h>
#include <readpassphrase.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sys/resource.h>
int main(int argc, const char *argv[]) {
 @autoreleasepool {
    struct rlimit noCore = {0,0};
    if (setrlimit(RLIMIT_CORE,&noCore) || argc != 2) return 2;
    NSDictionary *query = @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
      (__bridge id)kSecAttrService:@"tech.martinshome.moki.local.openai.v1",
      (__bridge id)kSecAttrAccount:@"moki-local"};
    NSMutableDictionary *item = [query mutableCopy];
    if (!strcmp(argv[1],"status"))
        return SecItemCopyMatching((__bridge CFDictionaryRef)query,NULL)==errSecSuccess ? 0:1;
    if (!strcmp(argv[1],"pipe")) {
        struct stat st;
        if (fstat(1,&st) || (!S_ISFIFO(st.st_mode) && !S_ISSOCK(st.st_mode))) return 2;
        item[(__bridge id)kSecReturnData]=@YES;
        CFTypeRef result=NULL;
        if (SecItemCopyMatching((__bridge CFDictionaryRef)item,&result)!=errSecSuccess) return 1;
        NSData *secret=CFBridgingRelease(result);
        return write(1,secret.bytes,secret.length)==(ssize_t)secret.length ? 0:1;
    }
    if (strcmp(argv[1],"set") || !isatty(0)) return 2;
    char buf[1024]={0};
    if (!readpassphrase("Chave OpenAI do Moki (oculta): ",buf,sizeof(buf),RPP_REQUIRE_TTY)) return 1;
    size_t len=strlen(buf);
    if (len<24 || len>=sizeof(buf)-1 || strncmp(buf,"sk-",3) ||
        strspn(buf,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")!=len) {
        memset_s(buf,sizeof(buf),0,sizeof(buf)); fputs("Formato inválido. Nada foi salvo.\n",stderr); return 1;
    }
    NSData *secret=[NSData dataWithBytes:buf length:len];
    memset_s(buf,sizeof(buf),0,sizeof(buf));
    item[(__bridge id)kSecValueData]=secret;
    OSStatus s=SecItemAdd((__bridge CFDictionaryRef)item,NULL);
    if (s==errSecDuplicateItem) {
        fputs("Já existe uma chave do Moki. Substituir? [s/N] ",stderr);
        if (getchar()!='s') return 1;
        s=SecItemUpdate((__bridge CFDictionaryRef)query,(__bridge CFDictionaryRef)@{(__bridge id)kSecValueData:secret});
    }
    if(s) {fprintf(stderr,"Falha no Chaves do macOS (%d).\n",(int)s);return 1;}
    puts("Chave do Moki salva no Chaves do macOS. Nenhuma chamada à API.");
    return 0;
 }
}
