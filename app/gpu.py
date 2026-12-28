"""The graphics cards as Vulkan sees them, which is what the speech engine uses. Prints [[name, kind, memory], …].

Run on its own by models.computer(): a driver that hangs or crashes then takes nothing with it.
"""
import ctypes
import json

KINDS = {1: "built in", 2: "card"}  # the others are virtual, or the processor pretending


class Create(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("next", ctypes.c_void_p), ("flags", ctypes.c_uint32), ("app", ctypes.c_void_p),
                ("layer_count", ctypes.c_uint32), ("layers", ctypes.c_void_p), ("extension_count", ctypes.c_uint32), ("extensions", ctypes.c_void_p)]


def number(raw, at, size=4):
    return int.from_bytes(raw[at:at + size], "little")


def cards():
    vk = ctypes.CDLL("libvulkan.so.1")
    instance, count = ctypes.c_void_p(), ctypes.c_uint32()
    if vk.vkCreateInstance(ctypes.byref(Create(1)), None, ctypes.byref(instance)):
        return []
    vk.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), None)
    devices = (ctypes.c_void_p * count.value)()
    vk.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), devices)
    found = []
    for device in devices[:count.value]:
        # VkPhysicalDeviceProperties: four numbers, the kind, then the name in 256 bytes.
        about = ctypes.create_string_buffer(4096)
        vk.vkGetPhysicalDeviceProperties(ctypes.c_void_p(device), about)
        # VkPhysicalDeviceMemoryProperties: 32 types, then the heaps as {size, flags}. Flag 1 is the card's own memory.
        memory = ctypes.create_string_buffer(2048)
        vk.vkGetPhysicalDeviceMemoryProperties(ctypes.c_void_p(device), memory)
        heaps = [264 + 16 * i for i in range(number(memory.raw, 260))]
        found.append([about.raw[20:276].split(b"\0")[0].decode(errors="replace"), KINDS.get(number(about.raw, 16)),
                      max((number(memory.raw, h, 8) for h in heaps if memory.raw[h + 8] & 1), default=0)])
    return found


if __name__ == "__main__":
    print(json.dumps(cards()))
