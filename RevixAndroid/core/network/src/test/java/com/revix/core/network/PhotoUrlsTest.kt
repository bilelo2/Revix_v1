package com.revix.core.network

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class PhotoUrlsTest {
    private val base = "https://api.revix.com.br"
    private val tenants = listOf("7", "oficina-a")

    @Test fun buildsUrlForOwnTenant() {
        val url = PhotoUrls.build(base, "7/abc123.jpg", tenants)
        assertEquals("https://api.revix.com.br/api/photos/7/abc123.jpg", url.toString())
    }

    @Test fun keepsBaseUrlPathPrefix() {
        val url = PhotoUrls.build("https://host.com/v1/", "7/a.jpg", tenants)
        assertEquals("https://host.com/v1/api/photos/7/a.jpg", url.toString())
    }

    @Test fun rejectsOtherTenant() {
        assertNull(PhotoUrls.build(base, "8/abc.jpg", tenants))
    }

    @Test fun rejectsPathTraversal() {
        assertNull(PhotoUrls.build(base, "7/../8/abc.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/..", tenants))
        assertNull(PhotoUrls.build(base, "../x.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/a..b.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/%2e%2e", tenants))
    }

    @Test fun rejectsExtraSlashesAndEmptySegments() {
        assertNull(PhotoUrls.build(base, "7/sub/abc.jpg", tenants))
        assertNull(PhotoUrls.build(base, "/7/abc.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7//abc.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/", tenants))
        assertNull(PhotoUrls.build(base, "abc.jpg", tenants))
        assertNull(PhotoUrls.build(base, "", tenants))
    }

    @Test fun rejectsExternalSchemeAndSpecialChars() {
        assertNull(PhotoUrls.build(base, "http://evil.com/x.jpg", tenants))
        assertNull(PhotoUrls.build(base, "https://evil.com/x.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/a.jpg?x=1", tenants))
        assertNull(PhotoUrls.build(base, "7/a b.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7" + "\\" + "a.jpg", tenants))
    }

    @Test fun rejectsExternalHttpBase() {
        assertNull(PhotoUrls.build("http://api.revix.com.br", "7/a.jpg", tenants))
        assertNotNull(PhotoUrls.build("http://10.0.2.2:8000", "7/a.jpg", tenants))
    }

    @Test fun rejectsInvalidBaseAndEmptyTenants() {
        assertNull(PhotoUrls.build("not a url", "7/a.jpg", tenants))
        assertNull(PhotoUrls.build(base, "7/a.jpg", emptyList()))
    }
}
