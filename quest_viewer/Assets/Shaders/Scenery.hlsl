#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
#include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"

// Where the player was put, set by ShotViewer. It leaves the head out, so nothing turns when that moves.
float4 _Viewpoint;  // w is the distance at which the lawn has its plain colours

// The hazy green of the far lawn, in sRGB from 0 to 255.
#define MIST_COLOR float3(184, 214, 87)
#define HAZE 0.58
