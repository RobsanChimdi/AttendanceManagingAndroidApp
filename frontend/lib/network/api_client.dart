import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';

import '../config/app_config.dart';

class ApiClient {
  static final String _baseUrl = AppConfig.apiBaseUrl;

  static final Dio _dio = Dio(
    BaseOptions(
      baseUrl: _validatedBaseUrl,
      connectTimeout: const Duration(seconds: 30),
      receiveTimeout: const Duration(seconds: 30),
    ),
  );

  static String get _validatedBaseUrl {
    final uri = Uri.parse(_baseUrl);
    const localHosts = {'localhost', '127.0.0.1', '10.0.2.2'};
    final isLocalEndpoint = localHosts.contains(uri.host);

    if (!kDebugMode && uri.scheme != 'https' && !isLocalEndpoint) {
      throw StateError('Release builds require an HTTPS API_URL.');
    }
    return _baseUrl;
  }

  static Dio get dio => _dio;

  static void setAuthToken(String token) {
    _dio.options.headers['Authorization'] = 'Bearer $token';
  }

  static void clearAuthToken() {
    _dio.options.headers.remove('Authorization');
  }
}
