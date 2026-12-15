/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */

import {
    BrowserClient,
    browserApiErrorsIntegration,
    dedupeIntegration,
    defaultStackParser,
    getCurrentScope,
    globalHandlersIntegration,
    httpContextIntegration,
    eventFiltersIntegration,
    makeFetchTransport
} from '@sentry/browser';

import {
    consentRequired,
    dntEnabled,
    getConsentCookie,
    gpcEnabled
} from './consent/utils.es6';

/**
 * Filter out non-useful / non-actionable errors.
 */
const options = {
    ignoreErrors: [
        '$ is not defined',
        'Event `Event` (type=unhandledrejection) captured as promise rejection',
        'NS_ERROR_ABORT', // https://mozilla.sentry.io/share/issue/3a480856d1784ecdb3d8bbd647df0a7b/
        'NS_ERROR_FAILURE', // https://mozilla.sentry.io/share/issue/6361b063ea0d4528ac0ef07e181fbb96/
        'NetworkError when attempting to fetch resource',
        'Non-Error promise rejection captured',
        "Unexpected token '<'"
    ]
};

// Sentry's PII deny list, matching its sendDefaultPii: false behaviour.
const PII_DENY = ['forwarded', '-ip', 'remote-', 'via', '-user'];

// Any field left out falls back to Sentry's permissive default, so list them all,
// including ones that only apply to newer SDK versions.
const dataCollection = {
    userInfo: false,
    cookies: false,
    httpHeaders: {
        request: { deny: PII_DENY },
        response: { deny: PII_DENY }
    },
    httpBodies: [],
    urlQueryParams: { deny: PII_DENY },
    graphQL: { document: false, variables: false },
    genAI: { inputs: false, outputs: false },
    mcp: { inputs: false, outputs: false },
    databaseQueryData: false,
    queues: false,
    stackFrameVariables: false
};

const SentryConsent = {
    /**
     * Enable tree shaking of unused Sentry JS integrations.
     * https://docs.sentry.io/platforms/javascript/configuration/tree-shaking/
     */
    initClient: () => {
        // Get Data Source Name (DSN)
        const sentryDsn = document
            .getElementsByTagName('html')[0]
            .getAttribute('data-sentry-dsn');

        const client = new BrowserClient({
            dsn: sentryDsn,
            sampleRate: 0.1,
            transport: makeFetchTransport,
            stackParser: defaultStackParser,
            dataCollection,
            integrations: [
                browserApiErrorsIntegration(),
                dedupeIntegration(),
                globalHandlersIntegration(),
                httpContextIntegration(),
                eventFiltersIntegration(options)
            ]
        });

        getCurrentScope().setClient(client);
        client.init();
    },

    /**
     * Handle 'mozConsentStatus' event.
     * @param {Object} e - Event object.
     */
    handleConsent: (e) => {
        const hasConsent = e.detail.analytics;

        if (hasConsent) {
            SentryConsent.initClient();
            window.removeEventListener(
                'mozConsentStatus',
                SentryConsent.handleConsent,
                false
            );
        }
    },

    /**
     * Initialize data consent for EU/EAA countries.
     */
    init: () => {
        /**
         * If either Global Privacy Control (GPC) or Do Not Track (DNT) are enabled
         * then we do not load Sentry.
         */
        if (gpcEnabled()) {
            return;
        }

        if (dntEnabled()) {
            return;
        }

        // If visitor is in the EU/EAA wait for a consent signal.
        if (consentRequired()) {
            window.addEventListener(
                'mozConsentStatus',
                SentryConsent.handleConsent,
                false
            );
        } else {
            /**
             * Else if outside of EU/EAA, do attribution
             * (unless consent cookie rejects analytics).
             */
            const cookie = getConsentCookie();

            if (cookie && !cookie.analytics) {
                return;
            }

            SentryConsent.initClient();
        }
    }
};

export default SentryConsent;
