#version 440

// Shows part of a texture inside a rectangle with rounded corners (smoothed edge).

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float edge;          // width of the smoothed edge in item units (one screen pixel)
    vec2 size;           // item size
    vec4 textureRect;    // shown part of the texture: x, y, width, height
    vec4 radii;          // top left, top right, bottom right, bottom left
};

layout(binding = 1) uniform sampler2D source;

void main()
{
    vec2 point = (qt_TexCoord0 - 0.5) * size;
    float radius = point.x < 0.0 ? (point.y < 0.0 ? radii.x : radii.w) : (point.y < 0.0 ? radii.y : radii.z);
    vec2 corner = abs(point) - size * 0.5 + radius;
    float outside = length(max(corner, 0.0)) + min(max(corner.x, corner.y), 0.0) - radius;
    float coverage = clamp(0.5 - outside / edge, 0.0, 1.0);
    fragColor = texture(source, textureRect.xy + qt_TexCoord0 * textureRect.zw) * (coverage * qt_Opacity);
}
