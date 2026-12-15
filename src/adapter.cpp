#include "layout.hpp"
#include "stages.hpp"
#include <cstdio>
#include <cstdlib>
#include <crt_externs.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <mach-o/loader.h>
#include <uuid/uuid.h>

// Private ABI. Only the target process and the pinned compiler may inspect it.
extern "C" bool original(const void *, void *, const void *, const void *)
    asm("__Z23IRCreateStageInFunctionPK10IRCompilerP16IRMetalLibBinaryPK18IRShaderReflectionRK19D3DMInputLayoutDesc");
extern "C" char *IRShaderReflectionCopyJSONString(const void *);
extern "C" void IRShaderReflectionFreeString(char *);
extern "C" dispatch_data_t IRMetalLibGetBytecodeData(const void *);
extern "C" unsigned long long IRMetalLibGetBytecodeSize(const void *);

namespace {
bool selected = false;

// The launcher checks SHA-256 on disk. Also check the actual loaded image.
bool knownConverter() {
    Dl_info info{};
    if (!dladdr(reinterpret_cast<const void *>(&IRShaderReflectionCopyJSONString), &info))
        return false;
    const auto *header = static_cast<const mach_header_64 *>(info.dli_fbase);
    if (!header || header->magic != MH_MAGIC_64 || header->cputype != CPU_TYPE_X86_64)
        return false;
    const auto *p = reinterpret_cast<const uint8_t *>(header + 1);
    size_t left = header->sizeofcmds;
    for (uint32_t i = 0; i < header->ncmds && left >= sizeof(load_command); ++i) {
        auto *cmd = reinterpret_cast<const load_command *>(p);
        if (cmd->cmdsize > left || cmd->cmdsize < sizeof(load_command)) return false;
        if (cmd->cmd == LC_UUID && cmd->cmdsize == sizeof(uuid_command)) {
            uuid_string_t uuid;
            uuid_unparse_upper(reinterpret_cast<const uuid_command *>(p)->uuid, uuid);
            return !strcmp(uuid, "FB83BFE5-3398-3952-BA7E-1BD62B673514");
        }
        p += cmd->cmdsize;
        left -= cmd->cmdsize;
    }
    return false;
}

__attribute__((constructor)) void selectImage() {
    // Wine passes the PE image as argv[1]. Later arguments may name other games.
    if (*_NSGetArgc() < 2 ||
        !stagein::targetMatches(getenv("STAGEIN_B4_TARGET"), (*_NSGetArgv())[1])) return;
    selected = knownConverter();
    fprintf(stderr, "[stagein] %s\n", selected ? "beta 4 adapter active" : "unsupported converter, inactive");
}

template<size_t N>
bool supply(void *out, const unsigned char (&bytes)[N], const char *name) {
    // The known IRMetalLibBinary holds a retained dispatch_data_t first.
    // Leave pre-existing payloads alone. Check ownership transfer via both accessors.
    dispatch_data_t previous = nullptr;
    memcpy(&previous, out, sizeof(previous));
    if (previous || IRMetalLibGetBytecodeData(out) || IRMetalLibGetBytecodeSize(out)) return false;
    auto data = dispatch_data_create(bytes, N, dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0),
                                     DISPATCH_DATA_DESTRUCTOR_DEFAULT);
    if (!data) return false;
    memcpy(out, &data, sizeof(data));
    if (IRMetalLibGetBytecodeData(out) != data || IRMetalLibGetBytecodeSize(out) != N) {
        memcpy(out, &previous, sizeof(previous));
        dispatch_release(data);
        return false;
    }
    fprintf(stderr, "[stagein] supplied %s (%zu bytes)\n", name, N);
    return true;
}

bool create(const void *compiler, void *out, const void *reflection, const void *desc) {
    using namespace stagein;
    if (selected && out && reflection && desc) {
        const auto layout = classify(*static_cast<const Layout *>(desc));
        if (layout != Variant::Unknown) {
            char *json = IRShaderReflectionCopyJSONString(reflection);
            const auto variant = match(layout, json);
            if (json) IRShaderReflectionFreeString(json);
            switch (variant) {
                case Variant::Full: return supply(out, full, "full");
                case Variant::Compact: return supply(out, compact, "compact");
                case Variant::Padded: return supply(out, padded, "padded");
                case Variant::Unknown: break;
            }
        }
    }
    return original(compiler, out, reflection, desc);
}
} // namespace

__attribute__((used, section("__DATA,__interpose"))) static const struct {
    const void *replacement;
    const void *source;
} hooks[] = {{reinterpret_cast<const void *>(&create), reinterpret_cast<const void *>(&original)}};
