import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from django_schema_viz.tests.qlab_registry_helpers import seed_qlab_registry
from django_schema_viz.utils.generation_definition import (
    normalize_generation_definition,
    validate_generation_definition,
)
from django_schema_viz.utils.generation_engine import GenerationEngine
from django_schema_viz.utils.generation_steps import GenerationStepValidationError
from infrastructure.models import (
    BusinessGroup,
    CloudProvider,
    Environment,
    Network,
    Region,
    Server,
    ServerTemplate,
    Subnet,
)

User = get_user_model()


class JsonSourceAndMatchGroupTests(TestCase):
    def setUp(self):
        seed_qlab_registry()
        self.user = User.objects.create_user(username="json-source-user")
        self.provider = CloudProvider.objects.create(name="FCI", slug="fci")
        self.region = Region.objects.create(
            provider=self.provider, name="Munich", code="muce", location="Munich"
        )
        self.bg = BusinessGroup.objects.create(
            name="fci0411",
            description=json.dumps(
                {
                    "clusterMap": {
                        "c023-muce-cl01": {
                            "clusterId": "domain-c8",
                            "cntHosts": 8,
                            "sumCores": 320,
                            "sumMemory": 6141,
                            "zoneA": True,
                            "zoneB": True,
                            "storagePool": "vds001c023mucex",
                        },
                        "c023-muce-cl02": {
                            "clusterId": "domain-c2001",
                            "cntHosts": 4,
                            "sumCores": 768,
                            "sumMemory": 49151,
                            "zoneA": True,
                            "zoneB": False,
                            "storagePool": "vds002c023mucex",
                        },
                    }
                }
            ),
        )
        self.env = Environment.objects.create(
            name="prod", env_type="prod", business_group=self.bg
        )
        self.network = Network.objects.create(
            name="vpc-main",
            cidr_block="10.0.0.0/16",
            region=self.region,
            environment=self.env,
            business_group=self.bg,
        )
        self.subnet_cl01 = Subnet.objects.create(
            name="c023-muce-cl01",
            cidr_block="10.0.1.0/24",
            subnet_type="private",
            network=self.network,
            availability_zone="zone-a",
        )
        self.subnet_unmatched = Subnet.objects.create(
            name="unassigned-subnet",
            cidr_block="10.0.2.0/24",
            subnet_type="public",
            network=self.network,
            availability_zone="zone-b",
        )
        self.tpl = ServerTemplate.objects.create(
            name="SLES15",
            os_family="Linux",
            os_version="15",
            provider=self.provider,
            image_id="img-sles15",
        )
        self.srv1 = Server.objects.create(
            hostname="sap-app-01",
            instance_type="c023-muce-cl01",
            status="running",
            subnet=self.subnet_cl01,
            template=self.tpl,
            environment=self.env,
            business_group=self.bg,
            tags={
                "volumes": [
                    {"id": "vol-1", "mount": "/hana/data", "sizeGb": 1024},
                    {"id": "vol-2", "mount": "/hana/log", "sizeGb": 512},
                ]
            },
        )
        self.srv2 = Server.objects.create(
            hostname="sap-app-02",
            instance_type="other-cluster",
            status="running",
            subnet=self.subnet_unmatched,
            template=self.tpl,
            environment=self.env,
            business_group=self.bg,
        )

    def _cluster_definition(self, *, keep_empty_clusters: bool = True, use_relation: bool = False):
        match_group = (
            {
                "targetStepId": "clusters",
                "targetField": "name",
                "sourceRelation": "subnet",
                "sourceFilter": {
                    "andOperation": [
                        {"field": "subnet_type", "op": "is", "value": "private"}
                    ]
                },
                "sourceField": "name",
            }
            if use_relation
            else {
                "targetStepId": "clusters",
                "targetField": "name",
                "sourceField": "instance_type",
            }
        )
        return normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["clusters", "servers"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "visibility": "visible",
                        "groupMode": "group",
                        "label": "Business Group",
                    },
                    "clusters": {
                        "id": "clusters",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "visibility": "visible",
                        "groupMode": "group",
                        "keepEmptyGroups": keep_empty_clusters,
                        "label": "Compute Cluster",
                        "jsonSource": {
                            "field": "description",
                            "path": "clusterMap",
                            "keyField": "name",
                            "idField": "clusterId",
                            "displayField": "name",
                        },
                        "subtitleFields": [
                            {"field": "cntHosts", "suffix": " Hosts"},
                            {"field": "sumCores", "suffix": " Cores"},
                            {"field": "sumMemory", "suffix": " GB"},
                            {"field": "zoneA", "whenTrue": "Zone A"},
                            {"field": "zoneB", "whenTrue": "Zone B"},
                            "storagePool",
                        ],
                    },
                    "servers": {
                        "id": "servers",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "visibility": "visible",
                        "groupMode": "none",
                        "label": "Server",
                        "matchGroup": match_group,
                    },
                },
            },
            user=self.user,
        )

    def test_json_source_expands_dict_with_subtitles_and_match_group_reparents_direct_field(self):
        definition = self._cluster_definition(keep_empty_clusters=True, use_relation=False)
        validate_generation_definition("infrastructure.BusinessGroup", definition, user=self.user)

        result = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            user=self.user,
        ).execute(record_pk=str(self.bg.pk))

        cluster_nodes = {n.display_name: n for n in result.nodes if "clusters" in n.step_ui_ids}
        self.assertEqual(set(cluster_nodes.keys()), {"c023-muce-cl01", "c023-muce-cl02"})
        self.assertTrue(cluster_nodes["c023-muce-cl01"].is_group)
        self.assertEqual(
            cluster_nodes["c023-muce-cl01"].fields["$subtitle"],
            "8 Hosts · 320 Cores · 6141 GB · Zone A · Zone B · vds001c023mucex",
        )
        self.assertEqual(
            cluster_nodes["c023-muce-cl02"].fields["$subtitle"],
            "4 Hosts · 768 Cores · 49151 GB · Zone A · vds002c023mucex",
        )

        # srv1 matches cl01; srv2 stays in root BusinessGroup
        srv1_node = next(n for n in result.nodes if n.display_name == "sap-app-01")
        srv2_node = next(n for n in result.nodes if n.display_name == "sap-app-02")
        bg_node = next(n for n in result.nodes if n.display_name == "fci0411")
        self.assertEqual(srv1_node.parent_id, cluster_nodes["c023-muce-cl01"].id)
        self.assertEqual(srv2_node.parent_id, bg_node.id)

        # Containment edge rewired from bg -> cl01 for srv1
        self.assertTrue(
            any(
                e.source == cluster_nodes["c023-muce-cl01"].id and e.target == srv1_node.id
                for e in result.edges
            )
        )
        self.assertFalse(
            any(e.source == bg_node.id and e.target == srv1_node.id for e in result.edges)
        )

    def test_match_group_via_relation_and_filter_and_empty_group_pruning(self):
        definition = self._cluster_definition(keep_empty_clusters=False, use_relation=True)
        validate_generation_definition("infrastructure.BusinessGroup", definition, user=self.user)

        result = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            user=self.user,
        ).execute(record_pk=str(self.bg.pk))

        cluster_nodes = {n.display_name: n for n in result.nodes if "clusters" in n.step_ui_ids}
        # cl02 had no matched servers and keepEmptyGroups=False, so it is pruned
        self.assertEqual(set(cluster_nodes.keys()), {"c023-muce-cl01"})
        srv1_node = next(n for n in result.nodes if n.display_name == "sap-app-01")
        self.assertEqual(srv1_node.parent_id, cluster_nodes["c023-muce-cl01"].id)

    def test_match_group_via_reverse_m2o_relation_with_filter(self):
        """Reverse M2O relation (like Server.attributes) resolves in one scoped bulk query."""
        definition = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["clusters", "networks"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "label": "Business Group",
                    },
                    "clusters": {
                        "id": "clusters",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "keepEmptyGroups": True,
                        "label": "Compute Cluster",
                        "jsonSource": {
                            "field": "description",
                            "path": "clusterMap",
                            "keyField": "name",
                            "idField": "clusterId",
                            "displayField": "name",
                        },
                    },
                    "networks": {
                        "id": "networks",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "networks",
                        "resolvedModelId": "infrastructure.Network",
                        "groupMode": "none",
                        "label": "Network",
                        "matchGroup": {
                            "targetStepId": "clusters",
                            "targetField": "name",
                            "sourceRelation": "subnets",
                            "sourceFilter": {
                                "andOperation": [
                                    {"field": "subnet_type", "op": "is", "value": "private"}
                                ]
                            },
                            "sourceField": "name",
                        },
                    },
                },
            },
            user=self.user,
        )
        validate_generation_definition("infrastructure.BusinessGroup", definition, user=self.user)
        result = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            user=self.user,
        ).execute(record_pk=str(self.bg.pk))

        cl01 = next(n for n in result.nodes if n.display_name == "c023-muce-cl01")
        net_node = next(n for n in result.nodes if n.model_name == "network")
        self.assertEqual(net_node.parent_id, cl01.id)

    def test_json_source_list_on_jsonfield_and_preview_structure(self):
        definition = normalize_generation_definition(
            {
                "rootStepId": "srv",
                "stepsById": {
                    "srv": {
                        "id": "srv",
                        "parentId": None,
                        "childIds": ["vols"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.Server",
                        "visibility": "visible",
                        "groupMode": "group",
                        "label": "Server",
                    },
                    "vols": {
                        "id": "vols",
                        "parentId": "srv",
                        "childIds": [],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.Server",
                        "visibility": "visible",
                        "groupMode": "none",
                        "label": "Volume",
                        "jsonSource": {
                            "field": "tags",
                            "path": "volumes",
                            "idField": "id",
                            "displayField": "mount",
                        },
                        "subtitleFields": [{"field": "sizeGb", "suffix": " GB"}],
                    },
                },
            },
            user=self.user,
        )
        validate_generation_definition("infrastructure.Server", definition, user=self.user)

        engine = GenerationEngine(
            root_model="infrastructure.Server",
            definition=definition,
            user=self.user,
        )
        result = engine.execute(record_pk=str(self.srv1.pk))
        vol_nodes = {n.display_name: n for n in result.nodes if "vols" in n.step_ui_ids}
        self.assertEqual(set(vol_nodes.keys()), {"/hana/data", "/hana/log"})
        self.assertEqual(vol_nodes["/hana/data"].fields["$subtitle"], "1024 GB")

        struct = engine.preview_structure()
        self.assertEqual(len(struct.nodes), 2)

    def test_validation_rejects_invalid_json_source_and_match_group(self):
        bad_json_field = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["bad"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                    },
                    "bad": {
                        "id": "bad",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "jsonSource": {"field": "does_not_exist"},
                    },
                },
            },
            user=self.user,
        )
        with self.assertRaises(GenerationStepValidationError):
            validate_generation_definition("infrastructure.BusinessGroup", bad_json_field, user=self.user)

        bad_match_target = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["servers"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                    },
                    "servers": {
                        "id": "servers",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "matchGroup": {
                            "targetStepId": "missing_step",
                            "sourceField": "hostname",
                        },
                    },
                },
            },
            user=self.user,
        )
        with self.assertRaises(GenerationStepValidationError):
            validate_generation_definition("infrastructure.BusinessGroup", bad_match_target, user=self.user)

    def test_child_aggregates_cross_ref_and_ratio_subtitles(self):
        """childAggregates computes count/sum/distinct over matched descendants and feeds ofField ratios."""
        self.bg.description = json.dumps(
            {
                "clusterMap": {
                    "c023-muce-cl01": {
                        "clusterId": "domain-c8",
                        "cntHosts": 8,
                        "sumCores": 320,
                        "sumMemory": 6141,
                    },
                    "c023-muce-cl02": {
                        "clusterId": "domain-c2001",
                        "cntHosts": 4,
                        "sumCores": 768,
                        "sumMemory": 49151,
                    },
                },
                "availableHardwareTypes": {
                    "m11": [{"clusterName": "c023-muce-cl01"}],
                    "m15": [{"clusterName": "c023-muce-cl02"}],
                    "m25": [{"clusterName": "c023-muce-cl02"}],
                },
            }
        )
        self.bg.save(update_fields=["description"])
        # Store numeric specs inside tags JSON so we can also test dotted sum + scale + round
        self.srv1.tags = {"cpu": 32, "ramMb": 262144}
        self.srv1.save(update_fields=["tags"])

        definition = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["clusters", "servers"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "label": "Business Group",
                    },
                    "clusters": {
                        "id": "clusters",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "keepEmptyGroups": True,
                        "label": "Compute Cluster",
                        "jsonSource": {
                            "field": "description",
                            "path": "clusterMap",
                            "keyField": "name",
                            "idField": "clusterId",
                            "displayField": "name",
                            "crossRef": [
                                {
                                    "path": "availableHardwareTypes",
                                    "matchField": "clusterName",
                                    "as": "hardwareTypes",
                                }
                            ],
                        },
                        "childAggregates": [
                            {"as": "vmCount", "op": "count", "stepId": "servers"},
                            {"as": "usedCores", "op": "sum", "stepId": "servers", "field": "tags.cpu"},
                            {
                                "as": "usedRamGb",
                                "op": "sum",
                                "stepId": "servers",
                                "field": "tags.ramMb",
                                "scale": 1 / 1024,
                                "round": 0,
                            },
                            {"as": "zones", "op": "distinct", "stepId": "servers", "field": "subnet.availability_zone"},
                        ],
                        "subtitleFields": [
                            {"field": "vmCount", "suffix": " VMs"},
                            {"field": "usedCores", "ofField": "sumCores", "suffix": " Cores"},
                            {"field": "usedRamGb", "ofField": "sumMemory", "suffix": " GB"},
                            {"field": "hardwareTypes", "prefix": "HW: "},
                            {"field": "zones", "prefix": "AZ: "},
                        ],
                    },
                    "servers": {
                        "id": "servers",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "groupMode": "none",
                        "label": "Server",
                        "matchGroup": {
                            "targetStepId": "clusters",
                            "targetField": "name",
                            "sourceField": "instance_type",
                        },
                    },
                },
            },
            user=self.user,
        )
        validate_generation_definition("infrastructure.BusinessGroup", definition, user=self.user)

        result = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            user=self.user,
        ).execute(record_pk=str(self.bg.pk))

        clusters = {n.display_name: n for n in result.nodes if "clusters" in n.step_ui_ids}
        self.assertEqual(
            clusters["c023-muce-cl01"].fields["$subtitle"],
            "1 VMs · 32/320 Cores · 256/6141 GB · HW: m11 · AZ: zone-a",
        )
        self.assertEqual(
            clusters["c023-muce-cl02"].fields["$subtitle"],
            "0 VMs · 0/768 Cores · 0/49151 GB · HW: m15, m25",
        )

    def test_hidden_lookup_step_does_not_suppress_sibling_visible_step_with_match_group(self):
        """Hidden lookup -> group + sibling visible step + matchGroup keeps scope strict."""
        definition = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["srv_env_lookup", "servers"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "label": "Business Group",
                    },
                    "srv_env_lookup": {
                        "id": "srv_env_lookup",
                        "parentId": "bg",
                        "childIds": ["env_group"],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "visibility": "hidden",
                        "label": "Server Lookup",
                    },
                    "env_group": {
                        "id": "env_group",
                        "parentId": "srv_env_lookup",
                        "childIds": [],
                        "relationship": "environment",
                        "resolvedModelId": "infrastructure.Environment",
                        "groupMode": "group",
                        "label": "Environment",
                    },
                    "servers": {
                        "id": "servers",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "groupMode": "none",
                        "label": "Server",
                        "matchGroup": {
                            "targetStepId": "env_group",
                            "targetField": "id",
                            "sourceRelation": "environment",
                            "sourceField": "id",
                        },
                    },
                },
            },
            user=self.user,
        )
        validate_generation_definition("infrastructure.BusinessGroup", definition, user=self.user)
        result = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            user=self.user,
        ).execute(record_pk=str(self.bg.pk))

        env_node = next(n for n in result.nodes if n.model_name == "environment")
        srv_nodes = [n for n in result.nodes if n.model_name == "server"]
        self.assertEqual(len(srv_nodes), 2)
        for srv_node in srv_nodes:
            self.assertEqual(srv_node.parent_id, env_node.id)

    def test_generation_engine_skips_unreferenced_m2m_queries(self):
        """Concrete-only serialization avoids N+1 M2M queries on every rendered node."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from infrastructure.models import LoadBalancer

        lb = LoadBalancer.objects.create(
            name="lb-1", subnet=self.subnet_cl01, environment=self.env
        )
        lb.servers.add(self.srv1)

        definition = normalize_generation_definition(
            {
                "rootStepId": "env",
                "stepsById": {
                    "env": {
                        "id": "env",
                        "parentId": None,
                        "childIds": ["lbs"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.Environment",
                        "groupMode": "group",
                    },
                    "lbs": {
                        "id": "lbs",
                        "parentId": "env",
                        "childIds": [],
                        "relationship": "load_balancers",
                        "resolvedModelId": "infrastructure.LoadBalancer",
                        "groupMode": "none",
                    },
                },
            },
            user=self.user,
        )
        with CaptureQueriesContext(connection) as queries:
            result = GenerationEngine(
                root_model="infrastructure.Environment",
                definition=definition,
                user=self.user,
            ).execute(record_pk=str(self.env.pk))

        lb_node = next(n for n in result.nodes if n.model_name == "loadbalancer")
        self.assertNotIn("servers", lb_node.fields)
        self.assertFalse(
            any("loadbalancer_servers" in q["sql"] for q in queries),
            "Should not run M2M through-table queries for unreferenced ManyToManyFields",
        )
