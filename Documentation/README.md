# Project documentation

This index links to project guides and canonical module documentation. Last reviewed: 23 October 2026, Asia/Calcutta. Dated reports describe their own revision and validation scope.

## Start here

- [Project context](../PROJECT_CONTEXT.md): architecture, evidence baseline and next milestones.
- [Working instructions](../AGENTS.md) and [setup](../Readme.md).
- [System roadmap](SYSTEM_ROADMAP_AND_STATUS.md).

## Application and operations

- [GitHub Actions continuous integration](CONTINUOUS_INTEGRATION.md): automated frontend checks and browser diagnostics.
- [Google Maps setup](GOOGLE_MAPS_SETUP.md).
- [Aerial findings in the shared map](AERIAL_FINDINGS.md).
- [GIS contracts](GEOSPATIAL_INTEGRATION.md), [ward provenance](WARD_BOUNDARIES.md), [drone map delivery](DRONE_MAP.md).
- [LunchBox integration](LUNCHBOX_INTEGRATION.md), [Ubuntu storage operations](UBUNTU_STORAGE_PILOT.md).
- [Two-backend local setup and routes](../Readme.md#connect-both-backends-locally), [incoming ARSHA deployment scope](../deploy/DEPLOYMENT.md).
- [Optional Chatbot adapter and failure containment](CHATBOT_SERVICE.md).
- [Implementation checkpoints](IMPLEMENTATION_CHECKPOINTS.md).
- [Historical UI design](IN-VBDM_Dashboard_UI_UX_Design_Specification.md) and [project background](Mosquito_Surveillance_Project_Context_Handoff_v4.md).

## Aerial intelligence

- [Drone workspace](../Aerial_Intelligence/Drone_First_Flight/README.md) and [layout pointers](../Aerial_Intelligence/Drone_First_Flight/project_layout.json).
- [Frozen annotation rules](../Aerial_Intelligence/Drone_First_Flight/docs/taxonomy/annotation_rules_v1/Annotation_Rules_v1.md).
- [Orthophoto dataset summary](../Aerial_Intelligence/Drone_First_Flight/datasets/releases/annotation_expansion_v1_1/Dataset_Summary.md).
- [Current raw identity decisions](../Aerial_Intelligence/Drone_First_Flight/reviews/raw_adjudication_v3/Summary.md).
- [Raw detection candidate report](../Aerial_Intelligence/Drone_First_Flight/datasets/releases/raw_detection_annotation_v1/Report.md).
- [Workspace tooling](../Aerial_Intelligence/Drone_First_Flight/tooling/README.md).

The candidate awaits user dataset review; identity, geometry, quality, export eligibility and training authorization are separate decisions. Source/release documentation stays with its scientific artifacts.

## Chatbot

- [README](../Chatbot/README.md), [architecture](../Chatbot/ARCHITECTURE.md), [integration contract](../Chatbot/docs/CHATBOT_INTEGRATION_CONTRACT.md).
- [Roadmap](../Chatbot/ROADMAP.md), [progress](../Chatbot/PROGRESS.md), [canonical evaluation](../Chatbot/CANONICAL_EVALUATION.md).
- [Dataset documentation](../Chatbot/DATASET.md), [dataset inventory](../Chatbot/dataset/metadata/dataset_inventory.md).
- [Authorization decisions](../Chatbot/adr/008-rbac-authorization-model.md), [individual staff identity](../Chatbot/adr/010-individual-staff-identity.md).

The module has separate credentials, storage and runtime prerequisites. Its historical feature reports do not establish integration with the surveillance application's API or lifecycle.
