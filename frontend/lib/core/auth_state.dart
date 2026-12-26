/// Global auth + navigation state (ChangeNotifier via provider).
library;

import 'dart:math' show Random;
import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api_client.dart';
import 'config.dart';
import 'token_store.dart';
import '../services/dongle/dongle_settings.dart';

enum LoginOutcome { ok, mfaRequired, mfaSetupRequired, failed, serverOffline }

/// Credentials live in secure storage (Keystore/Keychain) so they are not
/// readable as plaintext on disk / from app backups. Non-sensitive prefs
/// (dark mode, server picker) stay in SharedPreferences.
class AuthState extends ChangeNotifier {
  AuthState() {
    _restore();
  }

  /// Gate for the test-only constructor. Throws [UnsupportedError] whenever the
  /// build is not a debug build, so a stray `AuthState.test()` instantiation
  /// can never carry a hardcoded token into a release build.
  static void _requireDebugMode() {
    if (kDebugMode) return;
    throw UnsupportedError(
      'AuthState.test() is for tests only and must not be used in release '
      'builds. Use a fake AuthState subclass or the real AuthState() instead.',
    );
  }

  /// Test-only constructor. Throws [UnsupportedError] in release builds so a
  /// stray instantiation can never carry a hardcoded token into production.
  /// The token is randomised per instance (not a constant) so it cannot be
  /// reused across test runs.
  @visibleForTesting
  AuthState.test({
    required ApiClient api,
  })  : _client = api,
        _token = _randomTestToken(),
        _role = 'user',
        _freeAccount = false {
    _requireDebugMode();
    notifyListeners();
  }

  String? _token;
  String? _refreshToken;
  String? _role;
  String? _userId;
  String? _mfaToken;
  bool _darkMode = true;
  bool _signupEnabled = true;
  bool _licenseEnabled = false;
  bool _householdsEnabled = false;
  bool _insightsPackEnabled = false;
  bool _servicePlanEnabled = false;
  bool _freeAccount = false;
  /// Household feature enabled only when both the compile-time flag
  /// (`--dart-define=HOUSEHOLDS_ENABLED=true`) and the server flag from
  /// `/auth/config` are on (PRD §A8).
  bool get householdsEnabled => _householdsEnabled && AppConfig.householdsEnabled;
  /// Ownership insights pack enabled only when both the compile-time flag
  /// (`--dart-define=INSIGHTS_PACK_ENABLED=true`) and the server flag from
  /// `/auth/config` are on (AUT-405 Phase 1).
  bool get insightsPackEnabled =>
      _insightsPackEnabled && AppConfig.insightsPackEnabled;
  /// Explainable service plan enabled when compile-time flag is on.
  /// Server-side 404 handling hides the entry when the flag is off.
  bool get servicePlanEnabled => AppConfig.servicePlanEnabled;
  String? get token => _token;
  String? get role => _role;
  String? get userId => _userId;
  String? get mfaTokenHint => _mfaToken;
  bool get darkMode => _darkMode;
  bool get isLoggedIn => _token != null;
  bool get isAdmin => _role == 'admin';
  bool get isDemo => _role == 'demo';
  /// Free-tier accounts cannot access premium features (Community Garage).
  bool get freeAccount => _freeAccount;
  bool get premium => !_freeAccount;
  /// Whether this server allows self-service signup (from /auth/config).
  bool get signupEnabled => _signupEnabled;
  /// Whether the licence/upgrade feature is enabled on this server
  /// (LICENSE_ENABLED env var; on for hosted, off for demo/default).
  bool get licenseEnabled => _licenseEnabled;

  Future<void> toggleThemeMode() async {
    _darkMode = !_darkMode;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('dark_mode', _darkMode);
    notifyListeners();
  }

  final TokenStore _tokens = TokenStore();
  ApiClient? _client;
  ApiClient get api => _client!;

  /// Reads the stored session, migrating the legacy SharedPreferences copy
  /// (written before this change) into secure storage on first read. Returns
  /// true when plaintext tokens were found and wiped — the caller must force
  /// re-authentication (AUT-3105).
  Future<(String?, String?, String?, bool)> _restoreTokens() async {
    final (token, refreshToken, role, needsReauth) =
        await _tokens.readWithMigration();
    _token = token;
    _refreshToken = refreshToken;
    _role = role;
    _needsReauth = needsReauth;
    return (token, refreshToken, role, needsReauth);
  }

  bool get needsReauth => _needsReauth;
  bool _needsReauth = false;

  Future<void> _restore() async {
    final prefs = await SharedPreferences.getInstance();
    await AppConfig.load();
    final (token, refreshToken, role, needsReauth) =
        await _restoreTokens();
    _darkMode = prefs.getBool('dark_mode') ?? true;
    _loadConfig();
    if (needsReauth || _token == null) {
      await serverChanged();
      return;
    }
    _client = ApiClient(_token, onRefresh: _refreshAccess);
    _refreshProfile();
    notifyListeners();
  }

  /// Fetches public server config (self-signup enabled, MFA enforced,
  /// licence feature enabled).
  Future<void> _loadConfig() async {
    try {
      final data = await _anonymous().get('/auth/config') as Map<String, dynamic>;
      _signupEnabled = data['signup_enabled'] != false;
      _licenseEnabled = data['license_enabled'] == true;
      _householdsEnabled = data['households_enabled'] == true;
      _insightsPackEnabled = data['insights_pack_enabled'] == true;
      notifyListeners();
    } catch (_) {
      // Defaults to enabled; the backend still enforces SELF_SIGNUP_ENABLED.
    }
  }

  /// Called after the user picks a server — resets any session and rebuilds
  /// the client against the new base URL.
  Future<void> serverChanged() async {
    _token = null;
    _refreshToken = null;
    _role = null;
    _userId = null;
    _client = null;
    _signupEnabled = true;
    _licenseEnabled = false;
    _householdsEnabled = false;
    _insightsPackEnabled = false;
    _freeAccount = false;
    await _tokens.clear();
    await DongleSettings.clear();
    _loadConfig();
    notifyListeners();
  }

  Future<void> _refreshProfile() async {
    try {
      final data = await _client!.get('/auth/me') as Map<String, dynamic>;
      _role = data['role'] as String?;
      _userId = data['id'] as String?;
      _freeAccount = data['free_account'] == true;
      await _tokens.write(token: _token!, refreshToken: _refreshToken, role: _role ?? 'user');
      notifyListeners();
    } catch (_) {}
  }

  Future<LoginOutcome> login(String email, String password) async {
    try {
      final data = await _anonymous().post(
        '/auth/login',
        {'email': email, 'password': password},
      ) as Map<String, dynamic>;
      if (data['mfa_setup_required'] == true && data['mfa_token'] != null) {
        _mfaToken = data['mfa_token'] as String;
        return LoginOutcome.mfaSetupRequired;
      }
      if (data['mfa_required'] == true && data['mfa_token'] != null) {
        _mfaToken = data['mfa_token'] as String;
        return LoginOutcome.mfaRequired;
      }
      await _persist(data);
      return LoginOutcome.ok;
    } on ApiException {
      // Server answered (even 401) — valid credentials failed.
      return LoginOutcome.failed;
    } catch (_) {
      // No HTTP response (network/timeout/DNS) — backend unreachable.
      return LoginOutcome.serverOffline;
    }
  }

  /// Verifies the second factor and completes a login in progress.
  Future<bool> verifyMfa(String mfaToken, String code) async {
    try {
      final data = await _anonymous().post(
        '/auth/mfa/verify',
        {'mfa_token': mfaToken, 'code': code},
      ) as Map<String, dynamic>;
      await _persist(data);
      return true;
    } catch (_) {
      return false;
    }
  }

  /// Starts MFA enrolment during a login in progress (enforced-MFA flow).
  Future<Map<String, dynamic>?> startMfaSetup(String mfaToken) async {
    try {
      return await _anonymous().post(
        '/auth/mfa/setup-session',
        {'mfa_token': mfaToken},
      ) as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }

  /// Completes MFA enrolment, returning true once the session is established.
  Future<bool> completeMfaSetup(String mfaToken, String code) async {
    try {
      final data = await _anonymous().post(
        '/auth/mfa/complete-setup',
        {'mfa_token': mfaToken, 'code': code},
      ) as Map<String, dynamic>;
      await _persist(data);
      return true;
    } catch (_) {
      return false;
    }
  }

  /// Requests a password-reset email (always succeeds; server hides existence).
  Future<void> requestPasswordReset(String email) async {
    await _anonymous().post(
      '/auth/password-reset/request',
      {'email': email},
    );
  }

  /// Registers a Free-tier account (hosted instance). Only display name + email
  /// are collected; the server emails a setup link to choose a password and
  /// enable MFA. No auto-login. Returns null on success, or an error message.
  Future<String?> signup({
    required String email,
    required String displayName,
  }) async {
    try {
      await _anonymous().post(
        '/auth/signup',
        {'email': email, 'display_name': displayName},
      );
      return null;
    } on ApiException catch (e) {
      return e.message;
    } catch (_) {
      return 'Could not create your account. Please try again.';
    }
  }

  /// Confirms a password reset with the emailed token.
  Future<bool> confirmPasswordReset(String token, String newPassword) async {
    try {
      await _anonymous().post(
        '/auth/password-reset/confirm',
        {'token': token, 'new_password': newPassword},
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<void> ackReauth() => _tokens.ackReauth();

  Future<void> logout() async {
    final refreshToken = _refreshToken;
    _token = null;
    _refreshToken = null;
    _role = null;
    _userId = null;
    _client = null;
    _freeAccount = false;
    await _tokens.clear();
    await DongleSettings.clear();
    if (refreshToken != null) {
      // Best effort, non-blocking: the server bumps the account's
      // token_version, killing every outstanding token.
      _anonymous().post('/auth/logout', {'refresh_token': refreshToken}).ignore();
    }
    notifyListeners();
  }

  /// Random per-instance test token — never a constant that could leak into a
  /// release build or be reused across test runs.
  static String _randomTestToken() => 'test-${Random().nextInt(0xffffffff).toRadixString(16).padLeft(8, "0")}';

  ApiClient _anonymous() => ApiClient(null);

  /// Exchanges the refresh token for a fresh pair when an access token expires.
  /// Returns the new access token, or null (forces re-login) on failure.
  Future<String?> _refreshAccess() async {
    final refreshToken = _refreshToken;
    if (refreshToken == null) return null;
    try {
      final data = await _anonymous().post(
        '/auth/refresh',
        {'refresh_token': refreshToken},
      ) as Map<String, dynamic>;
      final access = data['access_token'] as String?;
      if (access == null) return null;
      _token = access;
      _refreshToken = data['refresh_token'] as String?;
      await _tokens.write(
        token: access,
        refreshToken: _refreshToken,
        role: _role ?? 'user',
      );
      notifyListeners();
      return access;
    } catch (_) {
      return null;
    }
  }

  Future<void> _persist(Map<String, dynamic> map) async {
    final tokenPair = map['token_pair'];
    if (tokenPair is Map<String, dynamic>) {
      map = tokenPair;
    }
    _token = map['access_token'] as String?;
    _refreshToken = map['refresh_token'] as String?;
    _role = ((map['user'] as Map<String, dynamic>?) ?? {})['role'] as String?;
    _userId = ((map['user'] as Map<String, dynamic>?) ?? {})['id'] as String?;
    _client = ApiClient(_token!, onRefresh: _refreshAccess);
    await _tokens.write(token: _token!, refreshToken: _refreshToken, role: _role ?? 'user');
    await _tokens.ackReauth();
    notifyListeners();
  }
}
