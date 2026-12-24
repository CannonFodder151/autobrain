// Widget tests for the Ownership Insights report (AUT-405 Phase 1).
//
// The screen fetches GET /vehicles/{id}/insights-pack and offers a PDF export
// via GET .../export?format=pdf. These tests inject a fake ApiClient so they
// never hit the network and assert the populated report, the
// insufficient-history state and the sample marker.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/core/models.dart';
}