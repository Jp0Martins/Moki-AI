#import <AppKit/AppKit.h>
int main(void) {
    @autoreleasepool {
        NSData *input = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
        NSString *address = [[NSString alloc] initWithData:input encoding:NSUTF8StringEncoding];
        if (!address || address.length > 100) return 2;
        NSRegularExpression *expected = [NSRegularExpression
            regularExpressionWithPattern:@"^http://127[.]0[.]0[.]1:876[56]/moki/#token=[A-Za-z0-9_-]{43}$"
            options:0 error:NULL];
        NSRange all = NSMakeRange(0, address.length);
        if (!NSEqualRanges([expected rangeOfFirstMatchInString:address options:0 range:all], all)) return 2;
        return [[NSWorkspace sharedWorkspace] openURL:[NSURL URLWithString:address]] ? 0 : 1;
    }
}
