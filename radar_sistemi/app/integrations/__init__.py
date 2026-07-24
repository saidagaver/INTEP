"""
app/integrations — v5.2 (VOLUME IV §20): Enterprise Integration Platform.

This package introduces the "Canonical Data Model" (CDM) + Adapter
Pattern — the goal: to convert the DIFFERENT data formats of VARIOUS
radar/camera manufacturers (Bosch/Jenoptik/Vitronic/Hikvision/Dahua) AND
external government systems into a SINGLE, unified internal format
(CDM), so that core business logic such as `TrafficProcessingService`
NEVER needs to know a manufacturer-specific format.

NOTE (honesty): these adapters do NOT SPEAK REAL network protocols
(ONVIF, real manufacturer SDKs) — each is simply an EXAMPLE of "how this
manufacturer's raw format should be converted to the CDM" (an
instructional implementation of the Adapter Pattern). A real integration
must be built against real manufacturer SDK/protocol documentation.
"""
