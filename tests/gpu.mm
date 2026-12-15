#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 3) return 2;
        const bool tangent = !strcmp(argv[2], "full");
        const uint32_t blend = !strcmp(argv[2], "compact") ? 24 : 36;
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        NSError *error = nil;
        NSData *data = [NSData dataWithContentsOfFile:[NSString stringWithUTF8String:argv[1]]];
        if (!device || !data) return 3;
        dispatch_data_t bytes = dispatch_data_create(data.bytes, data.length,
            dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), DISPATCH_DATA_DESTRUCTOR_DEFAULT);
        id<MTLLibrary> stage_library = [device newLibraryWithData:bytes error:&error];
        if (!stage_library) { fprintf(stderr, "stage library: %s\n", error.description.UTF8String); return 4; }
        printf("Stage functions: %s\n", stage_library.functionNames.description.UTF8String);
        id<MTLFunction> stage = [stage_library newFunctionWithName:@"irconverter_stage_in_shader"];
        if (!stage) return 9;
        NSString *source = @R"METAL(
            #include <metal_stdlib>
            using namespace metal;
            struct VertexBufferAndLength { constant uchar *data; uint length; uint stride; };
            struct StageResult { float3 position; float3 normal;
                #if TANGENT
                float3 tangent;
                #endif
                float blendindices; float2 texcoord; };
            typedef StageResult StageFunction(constant VertexBufferAndLength *, uint, uint, uint);
            kernel void verify(constant VertexBufferAndLength *buffers [[buffer(0)]],
                               device uint *output [[buffer(1)]],
                               visible_function_table<StageFunction> functions [[visible_function_table(2)]],
                               uint index [[thread_position_in_grid]]) {
                output[index * 2 + 1] = 0xabc00000u + index;
                StageResult result = functions[0](buffers, index, 0, 0);
                output[index * 2] = as_type<uint>(result.blendindices);
                if(any(result.position != float3(float(index),2.0f,-4.0f)) ||
                   any(result.normal != float3(0.0f,1.0f,0.0f)) ||
                   #if TANGENT
                   any(result.tangent != float3(1.0f,0.0f,-1.0f)) ||
                   #endif
                   any(result.texcoord != float2(0.5f,-1.0f)))
                    output[index * 2] = 0xeeeeeeeeu;
                output[index * 2 + 1] = 0xabc10000u + index;
            }
        )METAL";
        MTLCompileOptions *options = [MTLCompileOptions new];
        options.preprocessorMacros = @{@"TANGENT": @(tangent ? 1 : 0)};
        options.languageVersion = MTLLanguageVersion3_2;
        id<MTLLibrary> caller_library = [device newLibraryWithSource:source options:options error:&error];
        if (!caller_library) { fprintf(stderr, "caller library: %s\n", error.description.UTF8String); return 5; }
        MTLComputePipelineDescriptor *descriptor = [MTLComputePipelineDescriptor new];
        descriptor.computeFunction = [caller_library newFunctionWithName:@"verify"];
        descriptor.linkedFunctions = [MTLLinkedFunctions new];
        descriptor.linkedFunctions.functions = @[stage];
        id<MTLComputePipelineState> pipeline = [device newComputePipelineStateWithDescriptor:descriptor
            options:MTLPipelineOptionNone reflection:nil error:&error];
        if (!pipeline) { fprintf(stderr, "pipeline: %s\n", error.description.UTF8String); return 6; }
        MTLVisibleFunctionTableDescriptor *table_descriptor = [MTLVisibleFunctionTableDescriptor new];
        table_descriptor.functionCount = 1;
        id<MTLVisibleFunctionTable> functions = [pipeline newVisibleFunctionTableWithDescriptor:table_descriptor];
        [functions setFunction:[pipeline functionHandleWithFunction:stage] atIndex:0];
        constexpr uint32_t count = 256;
        const uint32_t stride = blend + 8;
        id<MTLBuffer> vertices = [device newBufferWithLength:count * stride options:MTLResourceStorageModeShared];
        id<MTLBuffer> arguments = [device newBufferWithLength:16 options:MTLResourceStorageModeShared];
        id<MTLBuffer> output = [device newBufferWithLength:count * 8 options:MTLResourceStorageModeShared];
        memset(vertices.contents, 0, vertices.length);
        memset(output.contents, 0xff, output.length);
        for (uint32_t index = 0; index < count; ++index) {
            uint8_t *vertex = static_cast<uint8_t *>(vertices.contents) + index * stride;
            float xyz[] = {static_cast<float>(index),2,-4,0,1,0,1,0,-1};
            memcpy(vertex, xyz, blend);
            uint16_t uv[] = {0x3800,0xbc00};
            memcpy(vertex + blend + 4,uv,4);
            vertex[blend + 0] = static_cast<uint8_t>(index);
            vertex[blend + 1] = 0xcd; vertex[blend + 2] = 0xef; vertex[blend + 3] = 0x12;
        }
        uint64_t address = vertices.gpuAddress;
        uint32_t length = count * stride;
        memcpy(arguments.contents, &address, 8);
        memcpy(static_cast<uint8_t *>(arguments.contents) + 8, &length, 4);
        memcpy(static_cast<uint8_t *>(arguments.contents) + 12, &stride, 4);
        id<MTLCommandQueue> queue = [device newCommandQueue];
        id<MTLCommandBuffer> command = [queue commandBuffer];
        id<MTLComputeCommandEncoder> encoder = [command computeCommandEncoder];
        [encoder setComputePipelineState:pipeline];
        [encoder setBuffer:arguments offset:0 atIndex:0];
        [encoder setBuffer:output offset:0 atIndex:1];
        [encoder setVisibleFunctionTable:functions atBufferIndex:2];
        [encoder useResource:vertices usage:MTLResourceUsageRead];
        [encoder dispatchThreads:MTLSizeMake(count, 1, 1) threadsPerThreadgroup:MTLSizeMake(32, 1, 1)];
        [encoder endEncoding];
        [command commit];
        [command waitUntilCompleted];
        if (command.status == MTLCommandBufferStatusError) {
            fprintf(stderr, "GPU: %s\n", command.error.description.UTF8String); return 7;
        }
        const uint32_t *values = static_cast<const uint32_t *>(output.contents);
        for (uint32_t index = 0; index < count; ++index) {
            if (values[index * 2] != index || values[index * 2 + 1] != 0xabc10000u + index) {
                fprintf(stderr, "Mismatch %u: received 0x%x, expected 0x%x, execution marker 0x%x\n",
                    index, values[index * 2], index, values[index * 2 + 1]);
                return 8;
            }
        }
        printf("PASS %s: all 256 index bytes and adjacent attributes verified on GPU\n", argv[2]);
        return 0;
    }
}
