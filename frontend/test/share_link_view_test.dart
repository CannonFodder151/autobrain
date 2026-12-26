import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/community_garage/screens/share_link_view.dart';

class _FakeApi extends ApiClient {
  _FakeApi({this.notFound = false}) : super(null);
  final bool notFound;
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (notFound) throw ApiException(404, 'Build not found');
    return {
      'id': 'b1', 'title': 'Shared build', 'caption': 'cap',
      'author_display_name': 'Bob', 'server_name': 'S',
      'origin': 'local', 'snapshot': {'specs': {}}, 'photos': [],
      'like_count': 0, 'comment_count': 0,
    };
  }
}

void main() {
  SharedPreferences.setMockInitialValues({});
  testWidgets('missing token shows no-share-token error', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi()),
      child: const MaterialApp(home: ShareLinkView()),
    ));
    await tester.pumpAndSettle();
    expect(find.text('No share token in the link.'), findsOneWidget);
  });

  testWidgets('unavailable build shows could-not-find', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi(notFound: true)),
      child: const MaterialApp(home: ShareLinkView(token: 'tok1')),
    ));
    await tester.pumpAndSettle();
    expect(find.text('This build could not be found.'), findsOneWidget);
  });
}
